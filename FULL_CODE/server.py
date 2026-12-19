"""Loopback-only inventory and verification service. Python standard library."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
import contextlib
import scans
import csv
import datetime as dt
import hashlib
import json
import secrets
import sqlite3
import sys
import time
import webbrowser

CODE = Path(__file__).resolve().parent
REPORTS = CODE/'reports'
HOST = '127.0.0.1:8767'
SESSIONS = {}
REASONS = ['Physical count','Delivery','Damage','Missing stock','Sales correction','Return','Other']
IST = dt.timezone(dt.timedelta(hours=5,minutes=30))


@contextlib.contextmanager
def database(write=False):
    with contextlib.closing(sqlite3.connect(REPORTS/'checks.sqlite3',timeout=10)) as db:
        db.row_factory = sqlite3.Row
        with db:
            if write:
                db.execute('BEGIN IMMEDIATE')
            yield db


def initialize():
    global stores, allowed
    with (CODE.parent/'submission'/'R1_predictions.csv').open(encoding='utf8') as f:
        allowed = {'/'.join((r['store_id'],r['date'],r['sku_id'])) for r in csv.DictReader(f)}
    seed = json.loads((REPORTS/'inventory.json').read_text(encoding='utf8'))
    stores = seed['stores']
    with database(True) as db:
        for statement in [
            'CREATE TABLE IF NOT EXISTS current_checks(item TEXT PRIMARY KEY,outcome INTEGER)',
            'CREATE TABLE IF NOT EXISTS history(item TEXT,outcome INTEGER,utc TEXT DEFAULT CURRENT_TIMESTAMP)',
            'CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY COLLATE NOCASE,role TEXT,salt BLOB,digest BLOB)',
            '''CREATE TABLE IF NOT EXISTS stock(store TEXT,sku TEXT,product TEXT,category TEXT,
               qty INTEGER CHECK(qty>=0),observed TEXT,version INTEGER DEFAULT 0,PRIMARY KEY(store,sku))''',
            '''CREATE TABLE IF NOT EXISTS changes(id INTEGER PRIMARY KEY,store TEXT,sku TEXT,
               before INTEGER,after INTEGER,reason TEXT,note TEXT,actor TEXT,stamp TEXT,
               reversed_id INTEGER,large INTEGER)''',
            'CREATE INDEX IF NOT EXISTS by_store ON changes(store,id)',
            """CREATE TRIGGER IF NOT EXISTS no_change BEFORE UPDATE ON changes
            BEGIN SELECT RAISE(ABORT,'History is append-only'); END""",
            """CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON changes
            BEGIN SELECT RAISE(ABORT,'History is append-only'); END"""]:
            db.execute(statement)
        db.executemany('INSERT OR IGNORE INTO stock(store,sku,product,category,qty,observed) VALUES(?,?,?,?,?,?)',seed['items'])
        scans.setup(db)


class Problem(Exception):
    def __init__(self,message,code=400):
        self.code=code
        super().__init__(message)


def check(ok,message='Invalid request',code=400):
    if not ok:
        raise Problem(message,code)


def adjust(db,data,actor):
    """Caller holds an immediate transaction, so two edits cannot race."""
    store,sku = data['store'],data['sku']
    item = db.execute('SELECT * FROM stock WHERE store=? AND sku=?',(store,sku)).fetchone()
    check(item,'Product not found',404)
    check(type(data['version']) is int and data['version']==item['version'],
          'Someone changed this item. Close and reopen it to review current stock.',409)
    note=data.get('note','')
    check(isinstance(note,str) and len(note)<=300,'Remarks must be at most 300 characters.')
    undo=None
    if data.get('undo') is True:
        prior=db.execute('SELECT * FROM changes WHERE id=?',(item['version'],)).fetchone()
        check(prior,'No earlier adjustment')
        undo=prior['id']
        qty,reason=prior['before'],'Undo #'+str(undo)
    else:
        qty,reason=data['qty'],data['reason']
        check(type(qty) is int and 0<=qty<=1000000,'Enter a whole number from 0 to 1,000,000.')
        check(reason in REASONS and (reason!='Other' or note.strip()),'Select a reason and explain Other.')
    old=item['qty']
    check(old!=qty,'The quantity has not changed.')
    large=abs(qty-old)>=20 or (old>0 and abs(qty-old)*2>=old)
    check(not large or data.get('confirm') is True,'Confirm the large adjustment first.')
    stamp=dt.datetime.now(IST).isoformat(timespec='seconds')
    event=db.execute('''INSERT INTO changes(store,sku,before,after,reason,note,actor,stamp,reversed_id,large)
              VALUES(?,?,?,?,?,?,?,?,?,?)''',(store,sku,old,qty,reason,note.strip(),actor,stamp,undo,int(large)))
    db.execute('UPDATE stock SET qty=?,version=? WHERE store=? AND sku=?',(qty,event.lastrowid,store,sku))
    return {'id':event.lastrowid,'qty':qty,'stamp':stamp}


def account(db,path,data,user):
    name,password=data['name'].strip(),data['password']
    check(1<=len(name)<=48 and name.isprintable() and isinstance(password,str) and 8<=len(password)<=128,
          'Use a name and a password of 8–128 characters.')
    if path=='/login':
        row=db.execute('SELECT * FROM users WHERE name=?',(name,)).fetchone()
        check(row and secrets.compare_digest(row['digest'],hashlib.pbkdf2_hmac(
            'sha256',password.encode(),row['salt'],600000)),'Incorrect name or password.',403)
        return {'name':row['name'],'role':row['role']}
    if path=='/setup':
        check(not db.execute('SELECT 1 FROM users').fetchone(),'Administrator already exists.',409)
        role='Admin'
    else:
        check(user.get('role')=='Admin','Admin required',403)
        role=data['role']
        check(role in ('Manager','Reviewer'))
    salt=secrets.token_bytes(16)
    digest=hashlib.pbkdf2_hmac('sha256',password.encode(),salt,600000)
    try:
        db.execute('INSERT INTO users VALUES (?,?,?,?)',(name,role,salt,digest))
    except sqlite3.IntegrityError:
        raise Problem('Account already exists.')
    return {'name':name,'role':role}


class Handler(BaseHTTPRequestHandler):
    def reply(self,value,mime='application/json',code=200,cookie=None):
        body=value if isinstance(value,bytes) else json.dumps(value).encode()
        self.send_response(code)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        if cookie is not None:
            self.send_header('Set-Cookie','shelf3='+cookie+'; HttpOnly; SameSite=Strict; Path=/')
        self.end_headers()
        self.wfile.write(body)

    def dispatch(self):
        check(self.headers.get('Host')==HOST,'Local use only',403)
        url=urlsplit(self.path)
        path=url.path
        jar=SimpleCookie(self.headers.get('Cookie',''))
        token=jar['shelf3'].value if 'shelf3' in jar else ''
        expires,user=SESSIONS.get(token,(0,{}))
        if expires<time.time():
            user={}
        if self.command=='GET':
            if path in ('/scan','/zxing.js') and user:
                file = 'scanner.html' if path=='/scan' else 'zxing.js'
                mime = 'text/html; charset=utf-8' if path=='/scan' else 'application/javascript'
                return self.reply((CODE/file).read_bytes(),mime)
            if path=='/' or (path=='/rounds' and user):
                page=CODE/'inventory.html' if path=='/' else REPORTS/'ShelfCheck.html'
                return self.reply(page.read_bytes(),'text/html; charset=utf-8')
            if path in ('/rounds','/scan'):
                self.send_response(303)
                self.send_header('Location','/')
                return self.end_headers()
            with database() as db:
                if path=='/session':
                    setup=not db.execute('SELECT 1 FROM users').fetchone()
                    return self.reply(dict(user,setup=setup,stores=stores if user else {},reasons=REASONS))
                check(user,'Sign in again',401)
                if path=='/checks':
                    return self.reply(dict(db.execute('SELECT item,outcome FROM current_checks')))
                check(path in ('/inventory','/catalog'),'Unknown page',404)
                store=parse_qs(url.query).get('store',[''])[0]
                check(store in stores,'Unknown store')
                db.execute('BEGIN')
                if path=='/catalog':
                    return self.reply(scans.catalog(db,store))
                items=db.execute('''SELECT s.*,c.stamp,c.actor,c.before,c.large FROM stock s
                      LEFT JOIN changes c ON c.id=s.version WHERE s.store=?
                      ORDER BY version DESC, product''',(store,))
                history=db.execute('SELECT * FROM changes WHERE store=? ORDER BY id DESC',(store,))
                return self.reply({'items':list(map(dict,items)),'history':list(map(dict,history))})
        check(self.headers.get('Origin')=='http://'+HOST and
              self.headers.get('Content-Type')=='application/json','Local requests only',403)
        length=int(self.headers.get('Content-Length','0'))
        check(0<length<=16384)
        data=json.loads(self.rfile.read(length))
        check(isinstance(data,dict))
        if path=='/logout':
            SESSIONS.pop(token,None)
            return self.reply({},cookie='')
        cookie=None
        with database(True) as db:
            if path in ('/login','/setup','/users'):
                result=account(db,path,data,user)
                if path!='/users':
                    cookie=secrets.token_urlsafe(32)
                    SESSIONS[cookie]=(time.time()+28800,result)
            else:
                check(user,'Sign in again',401)
                check(user['role'] in ('Manager','Admin'),'Read only',403)
                if path=='/scan':
                    check(data.get('store') in stores,'Unknown store')
                    if data.get('kind')=='link':
                        check(user['role']=='Admin','Only an admin can link codes',403)
                    result=scans.process(db,data,user['name'],check)
                elif path=='/adjust':
                    result=adjust(db,data,user['name'])
                elif path=='/checks':
                    key,value=data['key'],data['value']
                    check(key in allowed and type(value) is int and 0<=value<=4)
                    db.execute('INSERT OR REPLACE INTO current_checks VALUES (?,?)',(key,value))
                    db.execute('INSERT INTO history(item,outcome) VALUES (?,?)',(key,value))
                    result={'ok':True}
                else:
                    raise Problem('Unknown action',404)
        self.reply(result,cookie=cookie)

    def do_GET(self):
        try:
            self.dispatch()
        except Problem as e:
            self.reply({'error':str(e)},code=e.code)
        except (ValueError,KeyError,TypeError,AttributeError,OverflowError,sqlite3.ProgrammingError):
            self.reply({'error':'Invalid request'},code=400)
        except sqlite3.Error:
            self.reply({'error':'Database unavailable. Refresh and check the record.'},code=503)

    do_POST=do_GET


if __name__=='__main__':
    initialize()
    with ThreadingHTTPServer(('127.0.0.1',8767),Handler) as app:
        print('Open http://'+HOST+' in your browser. Press Ctrl+C to stop.',flush=True)
        if '--open' in sys.argv:
            webbrowser.open('http://'+HOST)
        try:
            app.serve_forever()
        except KeyboardInterrupt:
            pass
