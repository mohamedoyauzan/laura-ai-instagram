"""Duelo de ritmo del 29 de diciembre. Publicación única en hora de Madrid."""
import argparse
import hashlib
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import time, urllib.request, re
from instagram_publish import api_request, wait_until_ready, credentials

ROOT = Path(__file__).resolve().parent
SLOTS = {'duelo': '2026-12-29T20:00:00+01:00'}
def require(test, error):
    if not test:
        raise RuntimeError(error)

def check_time(now, due, prepare):
    lag = (now - due).total_seconds()
    if prepare:
        require(-21*3600 < lag < 0, 'Fuera del periodo de preparación')
    else:
        require(-24*60 <= lag <= 10*60, 'Fuera del margen de entrega')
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
    local = Path('posts/jordi/reels/duelo-20261229') / slot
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
        def verified(ext, expected):
            src=local.with_suffix(ext)
            require(hashlib.sha256((ROOT/src).read_bytes()).hexdigest()==expected,'Copia local incompleta')
            url='https://raw.githubusercontent.com/mohamedoyauzan/laura-ai-instagram/'+os.environ['GITHUB_SHA']+'/'+src.as_posix()
            for k in range(5):
                candidate=url+'?v='+str(k)
                try:
                    with urllib.request.urlopen(candidate,timeout=85) as r:
                        require(hashlib.sha256(r.read()).hexdigest()==expected,'Copia remota incompleta')
                    return candidate
                except OSError:
                    if k==4:raise
                    time.sleep(4)
        url=verified('.mp4','54fed69d459b674e8abd19b535048d6651385d4fe0300b2fb58295dc288078ce')
        cover=verified('.jpg','5f7a56440ff7a36f9e497c41846addcdeaf6aa475431a96b1d3c135408265afe')
        item = ig(uid+'/media',True,media_type='REELS',video_url=url,share_to_feed='true',
                  is_ai_generated='true',cover_url=cover,caption=caption)
        cid=str(item['id'])
        wait_until_ready(cid,token,360)
        check_time(now(), due, True)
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
    try:
        deliver(args.slot, args.stage=='prepare')
    except Exception as exc:
        print(type(exc).__name__,str(exc).replace(os.environ.get('INSTAGRAM_ACCESS_TOKEN') or 'XXXXX','***')[:180])
        raise SystemExit(1) from None

