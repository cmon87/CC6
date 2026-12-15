#!/usr/bin/env python3
"""Loopback-only diagnostic server; immutable evidence files, no shell execution."""
import base64, datetime, gzip, hashlib, http.server, json, pathlib, re, shutil, subprocess, uuid
ROOT=pathlib.Path(__file__).resolve().parent
EVIDENCE=pathlib.Path('/storage/emulated/0/Documents/CC6/evidence')
class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT),**kw)
    def do_GET(self):
        if self.path not in ('/','/preview.html','/RADION_terrain_preview.glb','/favicon.ico'):self.send_error(404);return
        if self.path=='/':self.path='/preview.html'
        super().do_GET()
    def reply(self,status,data):
        raw=json.dumps(data).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_POST(self):
        try:
            if self.path!='/evidence' or self.headers.get('Origin') not in ('http://127.0.0.1:8766','http://localhost:8766'):raise ValueError('Invalid request origin')
            n=int(self.headers.get('Content-Length','0'));assert 0<n<=20_000_000
            d=json.loads(self.rfile.read(n));r=d['report'];assert r['schema']==1 and r['stage']=='CC6 RADION independent native probe R02'
            EVIDENCE.mkdir(parents=True,exist_ok=True);assert shutil.disk_usage(EVIDENCE).free>=30_100_000_000
            stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8];p=EVIDENCE/('CC6_RADION_NATIVE_R02_'+stamp+'.json.gz');r['asset_sha256']=hashlib.sha256((ROOT/'RADION_terrain_preview.glb').read_bytes()).hexdigest()
            screenshot=d.get('screenshot');files=[]
            if screenshot:
                assert screenshot.startswith('data:image/png;base64,');raw=base64.b64decode(screenshot.split(',',1)[1],validate=True);assert raw.startswith(b'\x89PNG\r\n\x1a\n');png=p.with_name(p.name[:-8]+'.png');png.write_bytes(raw);r['screenshot_sha256']=hashlib.sha256(raw).hexdigest();files.append(png)
            with gzip.open(p,'xt',encoding='utf-8') as f:json.dump(r,f,ensure_ascii=False,allow_nan=False)
            files.append(p);backup='PASS'
            for f in files:
                remote='drive:CC6/evidence/'+f.name
                try:
                    subprocess.run(['rclone','copyto',str(f),remote,'--immutable','--contimeout','15s','--timeout','30s','--retries','1'],check=True,timeout=90,capture_output=True)
                    q=subprocess.run(['rclone','lsjson',remote,'--stat','--hash','--timeout','30s','--retries','1'],check=True,timeout=60,capture_output=True);m=json.loads(q.stdout);assert m['Size']==f.stat().st_size and {k.lower():v for k,v in m['Hashes'].items()}['md5']==hashlib.md5(f.read_bytes()).hexdigest()
                except Exception as e:backup='INCONCLUSIVE: '+str(e);break
            self.reply(200,{'file':p.name,'backup':backup})
        except Exception as e:self.reply(400,{'error':str(e)})
if __name__=='__main__':
    print('CC6 terrain diagnostic: http://127.0.0.1:8766/ — Ctrl+C stopt server',flush=True)
    http.server.ThreadingHTTPServer(('127.0.0.1',8766),Handler).serve_forever()
