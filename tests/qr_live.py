"""Read-only public contract check. Run inside the app with PYTHONPATH=/app."""
import os
import re
from urllib.parse import urlsplit

import httpx
from backend.app.qr.util import decode_image


def main():
    base = os.getenv('PUBLIC_BASE_URL', '').rstrip('/')
    with httpx.Client(base_url='http://127.0.0.1:8000', timeout=45, trust_env=False) as api:
        paths = api.get('/openapi.json').raise_for_status().json()['paths']
        assert '/api/artifacts/{ident}/qr' not in paths and '/api/upload' not in paths
        assert '/api/folders/{folder_id}/qr' in paths
        rows = api.get('/api/artifacts?limit=3').raise_for_status().json()['items']
        assert rows
        labels = set()
        for row in rows:
            ident = row['folder_id']
            assert row['id'] == ident and 'qr_url' not in row
            card = api.get(f'/api/folders/{ident}/qr?download=true').raise_for_status()
            assert card.headers['content-type'] == 'image/png'
            assert 'attachment' in card.headers['content-disposition']
            url = decode_image(card.content)
            assert url.startswith(base+'/f/') and url not in labels
            labels.add(url)
            token = urlsplit(url).path.removeprefix('/f/')
            assert re.fullmatch('[A-Za-z0-9_-]{43}',token)
            for code in (token, url, '/f/'+token):
                resolved = api.get('/api/qr/resolve',params={'code':code}).raise_for_status()
                assert resolved.json()['folder_id']==ident
            link = api.get('/f/'+token)
            assert link.status_code==302 and link.headers['location']=='/artifact/'+ident
            assert api.get(link.headers['location']).status_code==200
            for old in (ident, '/e/'+ident, '/artifact/'+ident):
                assert api.get('/api/qr/resolve',params={'code':old}).status_code==404
            for route in (f'/api/artifacts/{ident}/qr', f'/media/qrs/{ident}.png'):
                assert api.get(route).status_code in (403,404,410)
        print('PASS',len(rows),'folder QR downloads, redirects and retired legacy routes')


if __name__=='__main__':
    main()
