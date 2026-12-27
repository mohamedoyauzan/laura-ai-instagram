"""Dos publicaciones puntuales, en hora de Madrid, sin tocar la cola diaria."""
import argparse
import hashlib
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import time, urllib.request, re
from instagram_publish import api_request, wait_until_ready, credentials

ROOT = Path(__file__).resolve().parent
SLOTS = {
    'sentadillas': '2026-12-28T00:05:00+01:00',
    'dominadas': '2026-12-28T08:00:00+01:00',
}
def require(test, error):
    if not test:
        raise RuntimeError(error)

def check_time(now, due, prepare):
    lag = (now - due).total_seconds()
    if prepare:
        require(-21*3600 < lag < 0, 'Fuera del periodo de preparación')
    else:
        require(-16*60 <= lag <= 15*60, 'Fuera del margen de entrega')
    return max(0, -lag)

def deliver(slot, prepare):
    due = datetime.fromisoformat(SLOTS[slot])
    now = lambda: datetime.now(timezone.utc)
    check_time(now(), due, prepare)
    uid, token = credentials()
    def ig(path, post=False, **kv):
        return api_request(path,method='POST' if post else 'GET',params={'access_token':token,**kv})
    account = ig('me', fields='id,username')
    require(account['username']=='jordi_fitt' and str(account['id'])==uid=='29809222162014133', 'Cuenta distinta')
    local = Path('posts/jordi/reels/reto-28') / slot
    caption = (ROOT/local.with_suffix('.txt')).read_text(encoding='utf-8').strip()
    require(len(caption)>80, 'Falta el texto del Reel')
    first = caption.splitlines()[0]
    def match():
        rows = ig(uid+'/media', fields='caption,media_product_type,permalink', limit=40)['data']
        return next((r['permalink'] for r in rows if r.get('media_product_type')=='REELS' and r.get('caption','').startswith(first)), None)
    def report(link):
        require(link.startswith('https://www.instagram.com/reel/'), 'Revisar el enlace')
        print('Reel verificado', link)
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:
            print(f'[Ver Reel de @jordi_fitt]({link})',file=f)
    if prepare:
        require(not match(), 'El Reel ya existe en la cuenta')
        source=local.with_suffix('.mp4')
        video = ROOT/source
        require(video.stat().st_size>500000, 'Archivo incompleto')
        url='https://raw.githubusercontent.com/mohamedoyauzan/laura-ai-instagram/'+os.environ['GITHUB_SHA']+'/'+source.as_posix()
        with urllib.request.urlopen(url,timeout=80) as r:
            require(hashlib.sha256(r.read()).digest()==hashlib.sha256(video.read_bytes()).digest(), 'Archivo distinto en origen')
        item = ig(uid+'/media',True,media_type='REELS',video_url=url,share_to_feed='true',
                  is_ai_generated='true',thumb_offset='967' if slot=='dominadas' else '0',caption=caption)
        cid=str(item['id'])
        wait_until_ready(cid,token,360)
        with open(os.environ['GITHUB_OUTPUT'],'a') as f:print('prepared='+cid,file=f)
        print('Vídeo procesado en Instagram para @jordi_fitt. Hora de Madrid',due.isoformat())
        return
    cid=os.environ['PREPARED']
    require(cid.isdigit(), 'Falta el contenedor preparado')
    remaining=check_time(now(), due, False)
    if remaining>24: time.sleep(remaining-24)
    link=match()
    if link:
        report(link)
        return
    state=ig(cid,fields='status_code')['status_code']
    require(state in ('PUBLISHED','FINISHED'), 'El vídeo ya no está disponible')
    while (delay:=check_time(now(),due,False))>0:
        time.sleep(delay)
    # Una sola petición de publicación, siempre con el mismo contenedor.
    if state=='FINISHED':
        try:
            ig(uid+'/media_publish',True,creation_id=cid)
        except Exception:
            print('Respuesta incierta. Se comprobará la publicación sin repetir el envío.')
    for _ in range(24):
        time.sleep(5)
        try:
            link=match()
        except Exception:
            continue
        if link:
            report(link)
            return
    raise RuntimeError('No se pudo verificar el enlace de Instagram. No reenviar sin comprobarlo.')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('stage', choices=['prepare','publish'])
    parser.add_argument('slot', choices=list(SLOTS))
    args=parser.parse_args()
    deliver(args.slot,args.stage=='prepare')

