"use strict";
const byId = id => document.getElementById(id);
byId('example').addEventListener('click', () => {
  byId('pet').value = 'Milo'; byId('photos').value = '1';
  byId('description').value = 'Shy at first, playful indoors once settled. Dewormed. Message me to arrange a visit.';
  byId('badge').value = 'vaccination'; byId('tier').value = '5'; byId('pet').focus();
});
const download = byId('download-card');
if (download) download.addEventListener('click', () => {
  const canvas = document.createElement('canvas'); canvas.width = 1200; canvas.height = 630;
  const c = canvas.getContext('2d');
  if (!c) { byId('download-status').textContent='Could not draw the card. Try another browser.'; return; }
  c.fillStyle='#dcebd8'; c.fillRect(0,0,1200,630); c.fillStyle='#ffd479'; c.fillRect(64,54,450,49);
  c.fillStyle='#18372c'; c.font='bold 23px sans-serif'; c.direction='ltr'; c.textAlign='left';
  c.fillText('FURBOOST  /  SIMULATION ONLY',81,87);
  c.font='bold 74px Georgia'; c.fillText(byId('card-name').textContent,64,236,1060);
  c.font='bold 41px sans-serif'; c.fillText(byId('card-badge').textContent,64,316,1060);
  c.font='bold 85px Georgia'; c.fillText(byId('card-amount').textContent,64,429,1060);
  c.fillRect(64,488,1072,2); c.font='29px sans-serif';
  c.fillText('Demo sponsor card · No real payment or transfer',64,551,1072);
  canvas.toBlob(blob => {
    if (!blob) { byId('download-status').textContent='Card export did not finish. Try again.'; return; }
    const link=document.createElement('a'); const url=URL.createObjectURL(blob);
    link.href=url; link.download='furboost-demo-card.png'; document.body.append(link); link.click(); link.remove();
    setTimeout(() => URL.revokeObjectURL(url),10000); byId('download-status').textContent='Demo card sent to your browser downloads.';
  },'image/png');
});
