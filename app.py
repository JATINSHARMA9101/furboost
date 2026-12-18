"""FurBoost: stateless listing results and simulated sponsor receipts."""
from collections import deque
from html import escape
from pathlib import Path
from threading import Lock
from urllib.parse import parse_qs
from http.cookies import SimpleCookie, CookieError
import base64, hashlib, hmac, json, math, os, re, secrets, time, zipfile
import numpy as np
import lightgbm as lgb
from furboost_features import FEATURE_NAMES, SCHEMA_VERSION, listing_features, listing_checklist

HERE = Path(__file__).resolve().parent
BUNDLE = HERE / 'furboost_bundle.zip'
HTML = (HERE / 'index.html').read_text(encoding='utf-8')
JS = (HERE / 'ui.js').read_bytes()
SECRET = secrets.token_bytes(32)
BADGES = {'vaccination': 'Vaccination Boost', 'grooming': 'First Grooming', 'spotlight': 'Spotlight Week'}
TIERS = {'2': '$2 USD', '5': '$5 USD', '10': '$10 USD'}
MAX_BODY = 55_000
LOCK = Lock()
MODEL_LOCK = Lock()
WINDOW = deque()
QUOTAS = {}
REPLAY = {}
CSP = "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; img-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'self' https://huggingface.co"


def load_model():
    limits = {'furboost_features.py': 12_000, 'furboost_contract.json': 10_000,
              'furboost_report.json': 64_000, 'furboost_model.txt': 2_000_000}
    if BUNDLE.stat().st_size > 1_000_000:
        raise ValueError('unexpected bundle size')
    with zipfile.ZipFile(BUNDLE) as z:
        infos = z.infolist()
        if len(infos) != len(limits) or {i.filename for i in infos} != set(limits):
            raise ValueError('unexpected bundle files')
        if any(not 0 < i.file_size <= limits[i.filename] for i in infos):
            raise ValueError('unexpected file size')
        if z.read('furboost_features.py') != (HERE / 'furboost_features.py').read_bytes():
            raise ValueError('feature module differs from the Step 1 version')
        c = json.loads(z.read('furboost_contract.json'))
        report = json.loads(z.read('furboost_report.json'))
        if (c['schema_version'] != SCHEMA_VERSION or c['feature_names'] != list(FEATURE_NAMES)
            or c['model_file'] != 'furboost_model.txt'):
            raise ValueError('wrong feature contract')
        threshold = float(c['review_cutoff'])
        if not 0 <= threshold <= 1 or threshold != float(report['review_cutoff']):
            raise ValueError('invalid review cutoff')
        holdout = report['holdout']
        ap = {k: float(holdout[k]['average_precision']) for k in
              ('LightGBM', 'Logistic regression', 'Prevalence baseline')}
        if not all(0 <= v <= 1 for v in ap.values()):
            raise ValueError('invalid holdout AP')
        use_score = ap['LightGBM'] > max(ap['Logistic regression'], ap['Prevalence baseline'])
        if (c['outperformed_logistic_holdout_ap'] is not (ap['LightGBM'] > ap['Logistic regression'])
            or c['outperformed_prevalence_holdout_ap'] is not (ap['LightGBM'] > ap['Prevalence baseline'])):
            raise ValueError('inconsistent validation results')
        booster = lgb.Booster(model_str=z.read('furboost_model.txt').decode('utf-8'))
        if booster.feature_name() != list(FEATURE_NAMES) or booster.num_model_per_iteration() != 1:
            raise ValueError('model feature order or type differs')
    score(booster, '', None)
    return booster, threshold, use_score, ap


def score(model, description, photos):
    f = listing_features(description, photos)
    x = np.asarray([[f[n] for n in FEATURE_NAMES]], dtype=np.float64)
    with MODEL_LOCK:
        p = float(model.predict(x, num_threads=1)[0])
    if not math.isfinite(p) or not 0 <= p <= 1:
        raise ValueError('invalid score')
    return p


try:
    MODEL = load_model()
except Exception as exc:
    MODEL = None
    print(f'FurBoost startup: {exc.__class__.__name__}: {exc}', flush=True)


def sign(body):
    b64 = base64.urlsafe_b64encode(json.dumps(body, separators=(',', ':')).encode()).decode().rstrip('=')
    sig = hmac.new(SECRET, b64.encode(), hashlib.sha256).hexdigest()
    return b64 + '.' + sig


def verify(token, kind):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,1800}\.[0-9a-f]{64}', token):
        return None
    raw, sig = token.split('.')
    if not hmac.compare_digest(sig, hmac.new(SECRET, raw.encode(), hashlib.sha256).hexdigest()):
        return None
    obj = json.loads(base64.urlsafe_b64decode(raw + '=' * (-len(raw) % 4)))
    return obj if obj['kind'] == kind and obj['exp'] >= int(time.time()) else None


def session(env):
    try:
        jar = SimpleCookie(env.get('HTTP_COOKIE', '')[:8192]); item = jar.get('furboost')
    except CookieError:
        item = None
    old = verify(item.value if item else '', 'session')
    if old:
        return old['id'], None
    sid = secrets.token_urlsafe(18)
    value = sign({'kind':'session','id':sid,'exp':int(time.time()) + 86400})
    # SameSite protects top-level browsing; open the direct Space URL if the embedded preview blocks cookies.
    secure = '; Secure' if os.getenv('SPACE_ID') or env.get('wsgi.url_scheme') == 'https' else ''
    return sid, f'furboost={value}; Path=/; HttpOnly; SameSite=Lax; Max-Age=86400{secure}'


def form_token(sid):
    return hmac.new(SECRET, ('form:' + sid).encode(), hashlib.sha256).hexdigest()


def admit(sid, action):
    with LOCK:
        now = time.monotonic()
        while WINDOW and now - WINDOW[0] >= 60:
            WINDOW.popleft()
        if len(WINDOW) >= 90:
            return False
        WINDOW.append(now)
        for k, q in list(QUOTAS.items()):
            if now - q[0] >= 60:
                del QUOTAS[k]
        key = (sid, action)
        start, count = QUOTAS.get(key, (now, 0))
        if count >= (12 if action == '/review' else 6):
            return False
        QUOTAS[key] = (start, count + 1)
        return True


def options(values, selected):
    return ''.join(f'<option value="{escape(k)}"{" selected" if k == selected else ""}>{escape(v)}</option>' for k,v in values.items())


def card(data, sid, receipt=''):
    name, badge, tier = data['pet'], BADGES[data['badge']], TIERS[data['tier']]
    token = sign({'kind':'checkout','sid':sid,'id':secrets.token_hex(6),'pet':name,'badge':data['badge'],
                  'tier':data['tier'],'exp':int(time.time()) + 600}) if not receipt else ''
    checkout = (f'<form method="post" action="/simulate"><input type="hidden" name="csrf" value="{form_token(sid)}">'
                f'<input type="hidden" name="ticket" value="{escape(token)}"><button>Simulate sponsorship</button></form>') if token else ''
    return (f'<section class="panel"><h2>03 / Sponsor card</h2><div class="card"><span class="pill">Simulation only</span>'
            f'<h3 id="card-name">{escape(name)}</h3><p id="card-badge">{escape(badge)}</p>'
            f'<p class="amount" id="card-amount">{escape(tier)}</p><small>No real payment or transfer</small></div>'
            f'<div class="actions"><button type="button" class="secondary" id="download-card">Download card PNG</button>{checkout}</div>'
            '<small id="download-status" role="status"></small></section>')


def listing_result(data, sid):
    booster, cutoff, show, ap = MODEL
    tips = listing_checklist(data['description'], data['photos'])
    if show:
        p = score(booster, data['description'], data['photos'])
        label = 'Prioritize for review' if p >= cutoff else 'Standard review'
        detail = f'{label} · historical model score {p:.3f}. This is not a forecast for this pet.'
    else:
        detail = 'Checklist mode: the LightGBM score is hidden because holdout average precision did not beat both baselines.'
    return ('<section class="panel"><h2>02 / Listing review</h2>'
            f'<p>{escape(detail)}</p><p class="muted">Holdout AP · LightGBM {ap["LightGBM"]:.3f} · Logistic {ap["Logistic regression"]:.3f} · Prevalence {ap["Prevalence baseline"]:.3f}</p>'
            '<p><strong>Editing checklist</strong></p><ul>' + ''.join('<li>'+escape(t)+'</li>' for t in tips) + '</ul></section>' + card(data, sid))


def response(start, text, status='200 OK', kind='text/html; charset=utf-8', cookie=None):
    body = text.encode() if isinstance(text,str) else text
    headers = [('Content-Type',kind),('Content-Length',str(len(body))),('Content-Security-Policy',CSP),
               ('Cache-Control','no-store'),('X-Content-Type-Options','nosniff'),('Referrer-Policy','no-referrer')]
    if cookie:
        headers.append(('Set-Cookie',cookie))
    if status.startswith('429'):
        headers.append(('Retry-After','60'))
    start(status,headers)
    return [body]


def page(start, sid, cookie=None, data=None, status='200 OK', note='', result='', success=False):
    d = data or {}
    notice = f'<div class="notice {"success" if success else ""}" role="status">{escape(note)}</div>' if note else ''
    if not result:
        result = '<section class="panel"><h2>02 / Listing review</h2><p class="muted">Run a review to see editing suggestions and generate a demo sponsor card.</p></section>'
    fields = {'NOTICE':notice,'CSRF':form_token(sid),'PET':escape(d.get('pet','')),
              'DESCRIPTION':escape(d.get('description','')),'PHOTOS':escape(d.get('photos','')),
              'BADGES':options(BADGES,d.get('badge','vaccination')),'TIERS':options(TIERS,d.get('tier','5')),'RESULT':result}
    return response(start,re.sub(r'@@([A-Z]+)@@',lambda m:fields[m[1]],HTML),status,cookie=cookie)


def form(env):
    if env.get('CONTENT_TYPE','').split(';',1)[0].strip().lower() != 'application/x-www-form-urlencoded':
        raise ValueError('Use the demo form to submit your listing.')
    raw = env.get('CONTENT_LENGTH','')
    if not re.fullmatch(r'[0-9]{1,6}', raw) or not 0 < int(raw) <= MAX_BODY:
        raise OverflowError('Form is too large or empty. Shorten the description and try again.')
    data = parse_qs(env['wsgi.input'].read(int(raw)).decode('utf-8'),keep_blank_values=True,max_num_fields=12,errors='strict')
    if any(len(values) != 1 for values in data.values()):
        raise ValueError('One value per field is required.')
    return {k:v[0] for k,v in data.items()}


def application(env, start):
    method, path = env.get('REQUEST_METHOD'), env.get('PATH_INFO')
    if method == 'GET' and path == '/ui.js':
        return response(start,JS,kind='text/javascript; charset=utf-8')
    sid, cookie = session(env)
    if method == 'GET' and path == '/':
        note = '' if MODEL else 'Model unavailable. Upload the original furboost_bundle.zip at the Space root and check the Space logs.'
        return page(start,sid,cookie,note=note)
    if method != 'POST' or path not in ('/review','/simulate'):
        return response(start,'Not found.','404 Not Found','text/plain; charset=utf-8')
    if not admit(sid, path):
        return page(start,sid,cookie,status='429 Too Many Requests',note='Demo request limit reached. Wait one minute, then use your browser’s Back button and try again.')
    try:
        data = form(env)
    except OverflowError as exc:
        return page(start,sid,cookie,status='413 Payload Too Large',note=str(exc))
    except ValueError:
        return page(start,sid,cookie,status='400 Bad Request',note='Invalid form. Go back and resubmit using the demo page.')
    submitted_csrf = data.get('csrf','')
    if not re.fullmatch(r'[0-9a-f]{64}', submitted_csrf) or not hmac.compare_digest(submitted_csrf,form_token(sid)) or data.get('website'):
        return page(start,sid,cookie,status='403 Forbidden',note='Form session not accepted. Open the direct Space URL in a normal browser tab, reload and try again.')
    if path == '/review':
        d = {k:data.get(k,'') for k in ('pet','description','photos','badge','tier')}
        d['pet'] = ' '.join(d['pet'].split())
        valid = (0 < len(d['pet']) <= 60 and len(d['description']) <= 4000 and d['badge'] in BADGES and d['tier'] in TIERS
                 and (not d['photos'] or re.fullmatch(r'[0-9]{1,2}',d['photos']) and int(d['photos']) <= 30))
        if not valid:
            return page(start,sid,cookie,data={k:v[:4000] for k,v in d.items()},status='400 Bad Request',note='Use a pet name, valid badge and tier, and a whole photo count from 0 to 30 or leave it blank.')
        if not MODEL:
            return page(start,sid,cookie,data=d,status='503 Service Unavailable',note='Model unavailable. Check that the original Kaggle ZIP is uploaded.')
        try:
            result = listing_result(d,sid)
        except Exception as exc:
            print(f'FurBoost inference error: {type(exc).__name__}',flush=True)
            return page(start,sid,cookie,data=d,status='503 Service Unavailable',note='Could not score this listing. Please try again later.')
        return page(start,sid,cookie,data=d,result=result)
    ticket = verify(data.get('ticket',''),'checkout')
    if not ticket or ticket['sid'] != sid:
        return page(start,sid,cookie,status='400 Bad Request',note='Sponsor preview expired or belongs to another session. Build a new card to try again.')
    receipt = 'FB-' + ticket['id'].upper()
    now = int(time.time())
    with LOCK:
        for k, expiry in list(REPLAY.items()):
            if expiry < now:
                del REPLAY[k]
        repeat = receipt in REPLAY
        REPLAY[receipt] = ticket['exp']
    note = ('Already simulated. Same receipt ' if repeat else 'Sponsorship simulated. Demo receipt ') + receipt + '. No money was charged or transferred.'
    return page(start,sid,cookie,data=ticket,note=note,success=True,result=card(ticket,sid,receipt))


if __name__ == '__main__':
    from wsgiref.simple_server import make_server
    with make_server('127.0.0.1',7860,application) as server:
        print('FurBoost at http://127.0.0.1:7860',flush=True)
        server.serve_forever()
