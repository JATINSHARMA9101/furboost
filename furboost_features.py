import math
import re
import unicodedata

SCHEMA_VERSION = 'furboost-listing-v1'
MAX_DESCRIPTION_CHARS = 4000
MAX_PHOTOS = 30
TOPICS = {
    'mentions_temperament': r'\b(friendly|shy|playful|gentle|timid|affectionate|manja|mesra|pemalu)\b|亲人|活泼|害羞|温顺|溫順',
    'mentions_care': r'\b(vaccin\w*|deworm\w*|neuter\w*|spay\w*|vaksin\w*|mandul\w*|ubat cacing)\b|疫苗|绝育|絕育|驱虫|驅蟲',
    'mentions_home_fit': r'\b(indoor\w*|outdoor\w*|litter\s*(?:box|tray|trained)|good with|plays? well with|gets? along with|rumah|kanak-kanak)\b|室内|室內|猫砂|貓砂|相处|相處',
    'mentions_next_step': r'\b(contact|message me|whats\s*app|meet(?:ing)?|apply|hubungi|mesej|temu janji)\b|联系|聯繫|见面|見面|申请|申請',
}
FEATURE_NAMES = ('description_missing', 'log_description_chars', 'log_text_lines',
                 'photo_count_missing', 'log_photo_count', *TOPICS)


def photo_count(value):
    try:
        n = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(n) or n < 0 or not n.is_integer():
        return None
    return min(int(n), MAX_PHOTOS)


def listing_features(description='', photos=None):
    text = description if isinstance(description, str) else ''
    text = unicodedata.normalize('NFKC', text[:MAX_DESCRIPTION_CHARS]).strip().casefold()
    count = photo_count(photos)
    return {
        'description_missing': int(not text),
        'log_description_chars': math.log1p(sum(not c.isspace() for c in text)),
        'log_text_lines': math.log1p(sum(bool(line.strip()) for line in text.splitlines())),
        'photo_count_missing': int(count is None),
        'log_photo_count': math.log1p(count if count is not None else 0),
        **{name: int(bool(re.search(pattern, text))) for name, pattern in TOPICS.items()},
    }


def listing_checklist(description='', photos=None):
    f = listing_features(description, photos)
    count = photo_count(photos)
    tips = []
    if count is None:
        tips.append('Confirm the number of photos.')
    elif count < 2:
        tips.append('Consider adding a clear face photo and a full-body photo.')
    if f['description_missing']:
        tips.append('Add a short description based on what you have observed.')
    for key, tip in (
        ('mentions_temperament', 'Describe one behavior you have actually observed.'),
        ('mentions_care', 'State confirmed care needs or say what is not yet known.'),
        ('mentions_home_fit', 'Explain the home setup or accommodations that may suit this pet.'),
        ('mentions_next_step', 'Explain how an adopter can take the next step.'),
    ):
        if not f[key]:
            tips.append(tip)
    return tips or ['Double-check your facts and keep the listing up to date.']
