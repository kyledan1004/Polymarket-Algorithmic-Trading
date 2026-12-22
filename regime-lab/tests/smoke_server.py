"""Integration smoke check for a running localhost server. No private credentials."""
import json
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT='http://127.0.0.1:8766'


def get(path):
    with urlopen(ROOT+path,timeout=15) as response:
        return json.load(response)


def post(path,body,origin=ROOT):
    request=Request(ROOT+path,data=json.dumps(body).encode(),headers={'Content-Type':'application/json','Origin':origin})
    with urlopen(request,timeout=15) as response:
        return json.load(response)


def main():
    for path in ('/','/app.js','/style.css'):
        with urlopen(ROOT+path) as response:
            assert response.status==200
            assert response.headers.get('Content-Security-Policy')
    try:
        get('/.env')
        raise AssertionError('Unexpected file exposure')
    except HTTPError as exc:
        assert exc.code==404
    try:
        post('/api/heartbeat',{'active':True},'https://example.test')
        raise AssertionError('Unexpected cross-origin mutation')
    except HTTPError as exc:
        assert exc.code==403
    report=get('/api/report')
    assert report['synthetic'] is False
    for asset in ('japan225','natgas'):
        markets=get('/api/markets?asset='+asset)
        assert markets
        history=get('/api/history?slug='+markets[-1]['slug'])
        assert history['market']['asset']==asset
        raw=get('/api/raw?id='+str(markets[-1]['raw_id']))
        assert raw['url'].startswith('https://gamma-api.polymarket.com/')
        assert len(raw['sha256'])==64
        assert get('/api/audits?asset='+asset)
    try:
        post('/api/heartbeat',{'active':True})
        deadline=time.monotonic()+35
        while time.monotonic()<deadline:
            time.sleep(3)
            post('/api/heartbeat',{'active':True})
            status=get('/api/status')
            if all(asset in status['current'] for asset in ('japan225','natgas')):
                break
        assert status['collecting']
        print(json.dumps({'counts':status['counts'], 'current':{
            asset:{'error':status['current'].get(asset,{}).get('error'),
                   'opening':status['current'].get(asset,{}).get('market',{}).get('opening'),
                   'quotes':{side:{key:b.get(key) for key in ('bid','ask','observed','received')}
                             for side,b in status['current'].get(asset,{}).get('books',{}).items()}}
            for asset in ('japan225','natgas')}},indent=2))
    finally:
        post('/api/heartbeat',{'active':False})
    assert get('/api/status')['collecting'] is False
    print('PASS: static files, source records, history, audits, collection/pause, and origin protection')


if __name__=='__main__':
    main()
