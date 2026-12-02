import os, json, sqlite3, secrets, re
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from http.cookies import SimpleCookie
ROOT=Path(__file__).resolve().parent
DB=os.environ.get('ARCADE_DB',str(ROOT/'scores.sqlite3'))
GAMES={'galaga','tetris'}
def connect():
    c=sqlite3.connect(DB,timeout=10); c.row_factory=sqlite3.Row; return c
with connect() as c:
    c.execute('CREATE TABLE IF NOT EXISTS scores(game TEXT, player TEXT, nickname TEXT NOT NULL, score INTEGER NOT NULL, updated TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(game,player))')
class Handler(BaseHTTPRequestHandler):
    def send(self,data,status=200,kind='application/json; charset=utf-8',cookie=None):
        if not isinstance(data,bytes): data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status); self.send_header('Content-Type',kind); self.send_header('Content-Length',str(len(data))); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Cache-Control','no-store')
        if cookie:self.send_header('Set-Cookie',cookie)
        self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        u=urlparse(self.path)
        if u.path=='/api/scores':
            game=parse_qs(u.query).get('game',[''])[0]
            if game not in GAMES:return self.send({'error':'잘못된 게임'},400)
            with connect() as c: rows=c.execute('SELECT nickname,score FROM scores WHERE game=? ORDER BY score DESC,updated ASC,player ASC LIMIT 100',(game,)).fetchall()
            return self.send([dict(r,rank=i+1) for i,r in enumerate(rows)])
        name={'/':'index.html','/index.html':'index.html','/galaga2026_mobile.html':'galaga2026_mobile.html','/tetris2026_mobile.html':'tetris2026_mobile.html'}.get(u.path)
        if not name:return self.send({'error':'Not found'},404)
        self.send((ROOT/name).read_bytes(),kind='text/html; charset=utf-8')
    def do_POST(self):
        if self.path!='/api/scores':return self.send({'error':'Not found'},404)
        try:
            n=int(self.headers.get('Content-Length','0')); assert 0<n<=2048
            d=json.loads(self.rfile.read(n)); game=d['game']; nickname=d['nickname'].strip(); score=d['score']
            assert game in GAMES and 1<=len(nickname)<=20 and all(ch.isprintable() for ch in nickname) and type(score) is int and 0<=score<=100000000
        except Exception:return self.send({'error':'잘못된 점수 또는 닉네임'},400)
        jar=SimpleCookie()
        try:jar.load(self.headers.get('Cookie',''))
        except:pass
        player=jar['arcade_id'].value if 'arcade_id' in jar else ''
        if not re.fullmatch('[0-9a-f]{48}',player):player=secrets.token_hex(24)
        with connect() as c:
            c.execute('INSERT INTO scores(game,player,nickname,score) VALUES(?,?,?,?) ON CONFLICT(game,player) DO UPDATE SET nickname=excluded.nickname,score=excluded.score,updated=CURRENT_TIMESTAMP WHERE excluded.score>scores.score',(game,player,nickname,score))
            row=c.execute('SELECT score,updated FROM scores WHERE game=? AND player=?',(game,player)).fetchone()
            rank=c.execute('SELECT COUNT(*)+1 FROM scores WHERE game=? AND (score>? OR (score=? AND (updated<? OR (updated=? AND player<?))))',(game,row['score'],row['score'],row['updated'],row['updated'],player)).fetchone()[0]
        self.send({'rank':rank,'best':row['score']},cookie=f'arcade_id={player}; Path=/; HttpOnly; SameSite=Lax; Max-Age=31536000'+('; Secure' if os.environ.get('ARCADE_HTTPS')=='1' else ''))
if __name__=='__main__':
    port=int(os.environ.get('PORT','8000')); print(f'Arcade: http://localhost:{port}',flush=True); ThreadingHTTPServer(('0.0.0.0',port),Handler).serve_forever()
