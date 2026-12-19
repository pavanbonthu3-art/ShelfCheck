"""Barcode aliases, sightings and atomic receipt processing."""
import datetime as dt
import json
import re
import sqlite3


def demo_code(sku):
    import hashlib
    prefix='29'+str(int(hashlib.sha256(sku.encode()).hexdigest(),16)%10**10).zfill(10)
    return prefix+str(-sum(int(x)*(1+2*(i%2)) for i,x in enumerate(prefix))%10)


def setup(db):
    db.execute('CREATE TABLE IF NOT EXISTS barcodes(code TEXT PRIMARY KEY,sku TEXT,source TEXT,actor TEXT)')
    db.execute('''CREATE TABLE IF NOT EXISTS receipts(store TEXT,kind TEXT,ref TEXT,actor TEXT,
                stamp TEXT,lines TEXT,result TEXT,PRIMARY KEY(store,kind,ref))''')
    for (sku,) in db.execute('SELECT DISTINCT sku FROM stock'):
        code=demo_code(sku)
        db.execute("INSERT OR IGNORE INTO barcodes VALUES(?,?,'demo','system')",(code,sku))
        if db.execute('SELECT sku FROM barcodes WHERE code=?',(code,)).fetchone()[0]!=sku:
            raise ValueError('Demo barcode collision')


def catalog(db,store):
    items=[dict(x) for x in db.execute('''SELECT b.code,b.source,s.sku,s.product,s.qty FROM stock s
       JOIN barcodes b ON s.sku=b.sku WHERE store=? ORDER BY s.product''',(store,))]
    recent=[dict(x) for x in db.execute('''SELECT kind,ref,actor,stamp,result FROM receipts
        WHERE store=? ORDER BY rowid DESC LIMIT 30''',(store,))]
    return dict(items=items,recent=recent)


def process(db,data,actor,check):
    """Run inside one BEGIN IMMEDIATE transaction, including idempotency record."""
    store=data['store']
    kind=data['kind']
    if kind=='link':
        code,sku=data['code'],data['sku']
        check(isinstance(code,str) and re.fullmatch(r'[0-9A-Za-z._-]{3,64}',code),'Invalid barcode.')
        check(db.execute('SELECT 1 FROM stock WHERE store=? AND sku=?',(store,sku)).fetchone(),'Unknown item.')
        try:
            db.execute("INSERT INTO barcodes VALUES(?,?,'linked',?)",(code,sku,actor))
        except sqlite3.IntegrityError:
            check(False,'This barcode is already linked.',409)
        return {'linked':sku}
    check(kind in ('sale','delivery','sighting'),'Unknown action')
    ref=data['ref']
    check(isinstance(ref,str) and re.fullmatch(r'[A-Za-z0-9._:/-]{1,90}',ref),'Enter a valid unique receipt or scan ID.')
    lines=data['lines']
    check(isinstance(lines,dict) and 1<=len(lines)<=100,'Scan 1–100 distinct products.')
    raw=json.dumps(lines,sort_keys=True)
    last=db.execute('SELECT lines,result FROM receipts WHERE store=? AND kind=? AND ref=?',(store,kind,ref)).fetchone()
    if last:
        check(last['lines']==raw,'This reference was already used with different items.',409)
        return {'duplicate':True,'items':json.loads(last['result'])}
    grouped={}
    for code,n in sorted(lines.items()):
        check(type(n) is int and 1<=n<=1000000,'Enter positive whole units.')
        row=db.execute('SELECT sku FROM barcodes WHERE code=?',(code,)).fetchone()
        check(row,'Unlinked barcode. No stock changed.')
        sku=row[0]
        grouped[sku]=1 if kind=='sighting' else grouped.get(sku,0)+n
    stamp=dt.datetime.now(dt.timezone(dt.timedelta(hours=5,minutes=30))).isoformat(timespec='seconds')
    results=[]
    for sku,n in grouped.items():
        item=db.execute('SELECT qty,product FROM stock WHERE store=? AND sku=?',(store,sku)).fetchone()
        check(item,'This store does not carry the scanned product.')
        old=item['qty']
        new=old+{'sale':-n,'delivery':n,'sighting':0}[kind]
        check(new>=0,f"Insufficient stock for {item['product']}. Only {old} units available.",409)
        check(new<=1000000,'Stock limit exceeded.')
        if kind!='sighting':
            reason='Checkout sale' if kind=='sale' else 'Goods received'
            large=n>=20 or (old>0 and 2*n>=old)
            event=db.execute('''INSERT INTO changes(store,sku,before,after,reason,note,actor,stamp,large)
                     VALUES(?,?,?,?,?,?,?,?,?)''',(store,sku,old,new,reason,ref,actor,stamp,int(large)))
            db.execute('UPDATE stock SET qty=?,version=? WHERE store=? AND sku=?',(new,event.lastrowid,store,sku))
        results.append(dict(sku=sku,product=item['product'],before=old,after=new))
    db.execute('INSERT INTO receipts VALUES(?,?,?,?,?,?,?)',(store,kind,ref,actor,stamp,raw,json.dumps(results)))
    return {'duplicate':False,'items':results}
