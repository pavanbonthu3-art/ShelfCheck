"""Consume files exported by one trusted local device."""
import argparse, getpass, hashlib, http.cookiejar, json, time, urllib.request, urllib.error
from pathlib import Path

HOST='http://127.0.0.1:8767'
client=urllib.request.build_opener(urllib.request.ProxyHandler({}),
    urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def send(path,data):
    req=urllib.request.Request(HOST+path,json.dumps(data).encode(),headers={
        'Origin':HOST,'Content-Type':'application/json'})
    try:
        with client.open(req,timeout=20) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        msg=json.load(e)['error']
        if e.code in (401,403):
            raise SystemExit(msg)
        raise ValueError(msg) from e


def event(path,store,source):
    if source=='drone':
        from PIL import Image
        import zxingcpp
        with Image.open(path) as image:
            codes={r.text:1 for r in zxingcpp.read_barcodes(image) if r.valid}
        if not codes:
            raise ValueError('No readable code')
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        return dict(store=store,kind='sighting',ref='photo-'+digest,lines=codes)
    data=json.loads(path.read_text(encoding='utf-8-sig'))
    expected='paid' if source=='pos' else 'received'
    if not isinstance(data,dict) or data.get('status')!=expected or data.get('store')!=store:
        raise ValueError('Expected '+expected+' event for '+store)
    return dict(store=store,kind='sale' if source=='pos' else 'delivery',
                ref=data['ref'],lines=data['lines'])


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('source',choices=['pos','drone','delivery'])
    parser.add_argument('store')
    parser.add_argument('folder',type=Path)
    parser.add_argument('--once',action='store_true')
    args=parser.parse_args()
    if args.source=='drone':
        try:
            import PIL.Image, zxingcpp
        except ImportError:
            raise SystemExit('Install Pillow and zxing-cpp for automatic photo decoding.')
    args.folder.mkdir(exist_ok=True,parents=True)
    user=send('/login',dict(name=input('Local manager name: '),password=getpass.getpass()))
    if user['role']=='Reviewer':
        raise SystemExit('Manager account required.')
    extensions=['.png','.jpg','.jpeg'] if args.source=='drone' else ['.json']
    print('Watching',args.folder.resolve(),'for',args.source,args.store,flush=True)
    seen={}
    while True:
        for path in sorted(args.folder.iterdir()):
            if not path.is_file() or path.suffix.lower() not in extensions:
                continue
            signature=path.stat().st_mtime_ns
            if seen.get(path)==signature:
                continue
            try:
                payload=event(path,args.store,args.source)
                result=send('/scan',payload)
                print(path.name,'duplicate' if result['duplicate'] else 'saved',result['items'],flush=True)
            except (ValueError,KeyError,OSError) as e:
                print('Check file:',path.name,e,flush=True)
            seen[path]=signature
        if args.once:
            break
        time.sleep(2)


if __name__=='__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
