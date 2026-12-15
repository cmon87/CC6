#!/usr/bin/env python3
"""Local-only R03 Babylon compatibility candidate; explicit dependency preflight."""
import base64, datetime, gzip, hashlib, http.server, json, math, os, errno, re, pathlib, shutil, subprocess, sys, tempfile, urllib.request, urllib.parse, uuid, zipfile
ROOT=pathlib.Path(__file__).resolve().parent
ASSET_ROOT=pathlib.Path.home()/'CC6_BABYLON_R03'
REVISION='R03D'
EVIDENCE=pathlib.Path('/storage/emulated/0/Documents/CC6/evidence')
PORT=8784; VERSION='9.40.0'
TERRAIN_HASH='5206bc5f5bcbbbbce9fa43ed3d0169ef09b5e43805f2d0809c9c9bcdd645d0e4'
R02_ZIP_HASH='b57d0c0bdc398544a7eb08b326b88e7388f308e2d7a131cccafe46d33cdd71d7'
VENDOR_URL='https://cdn.babylonjs.com/v'+VERSION+'/'
VENDOR={'babylon.js':'babylon.js','babylonjs.loaders.min.js':'loaders/babylonjs.loaders.min.js','glslang.js':'glslang/glslang.js','glslang.wasm':'glslang/glslang.wasm','twgsl.js':'twgsl/twgsl.js','twgsl.wasm':'twgsl/twgsl.wasm'}
FILES={'buildings.glb':'3e5eaa40a201bd5e47dd4b33de9f6322d6a844e40d1e6d92fb893c4db719a7cc','water.glb':'a9556e9c8f6508e155c4152464ffe467bea3bb192885de6cfebb24f17ddb10ff'}
TERRAIN=None; LOCK=None

def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def rc(*args):
    p=subprocess.run(['rclone',*args,'--contimeout','15s','--timeout','45s','--retries','1'],check=True,capture_output=True,timeout=180);return p.stdout

def publish_new(source,target):
    expected=sha(source)
    with source.open('rb') as inp,target.open('xb') as out:
        shutil.copyfileobj(inp,out,1024*1024)
        out.flush();os.fsync(out.fileno())
    need(sha(target)==expected,'Published dependency hash mismatch')

def code_hashes():
    return {**{n:sha(ROOT/n) for n in ('app.js','index.html','style.css')},'serve.py':sha(__file__)}

def backup_files(files):
    for f in files:
        remote='drive:CC6/evidence/'+f.name
        try:
            rc('copyto',str(f),remote,'--immutable')
            m=json.loads(rc('lsjson',remote,'--stat','--hash'))
            need(m['Size']==f.stat().st_size and {k.lower():v for k,v in m['Hashes'].items()}['md5']==hashlib.md5(f.read_bytes()).hexdigest(),'Drive check failed')
        except Exception as e:return 'INCONCLUSIVE: '+str(e)
    return 'PASS'

def retry_feedback(name):
    need(isinstance(name,str) and re.fullmatch(r'CC6_BABYLON_R03D_FEEDBACK_(webgpu|webgl2)_\d{8}T\d{6}Z_[0-9a-f]{8}\.json\.gz',name),'Invalid receipt')
    p=EVIDENCE/name;need(p.is_file() and not p.is_symlink(),'Local receipt missing')
    with gzip.open(p,'rt') as f:r=json.load(f)
    validate_feedback(r['feedback']);need(r['ui_revision']==REVISION and r['feedback'] is not None,'Invalid receipt revision')
    png=p.with_name(p.name[:-8]+'.png');need(png.is_file() and not png.is_symlink() and sha(png)==r['screenshot_sha256'],'Screenshot missing or changed')
    return backup_files([png,p])

def open_server():
    for port in range(PORT,PORT+8):
        # Reuse an identical server instead of starting duplicates; never stop another process.
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{port}/health',timeout=.5) as r:info=json.loads(r.read(8192))
            if info.get('revision')==REVISION and info.get('code_sha256')==code_hashes():return None,port
        except Exception:pass
        try:return http.server.ThreadingHTTPServer(('127.0.0.1',port),Handler),port
        except OSError as e:
            if e.errno!=errno.EADDRINUSE:raise
    raise ValueError('No free port in 8784..8791; no existing server stopped')

def validate_feedback(f):
    if f is None:return
    need(isinstance(f,dict) and set(f)=={'category','score','comment','camera','layers'},'Invalid feedback fields')
    need(f['category'] in ('algemeen','terrein','gebouwen','water','beeldkwaliteit','bediening','performance'),'Invalid category')
    need(f['score'] is None or type(f['score']) is int and 1<=f['score']<=5,'Invalid score')
    need(isinstance(f['comment'],str) and len(f['comment'])<=4000 and (f['comment'].strip() or f['score'] is not None),'Invalid comment')
    c=f['camera'];need(isinstance(c,dict) and set(c)=={'alpha','beta','radius','target','position'},'Invalid camera')
    def finite(x):return type(x) in (float,int) and math.isfinite(x) and abs(x)<=1000000
    need(all(finite(c[k]) for k in ('alpha','beta','radius')) and c['radius']>0,'Invalid camera values')
    need(all(isinstance(c[k],list) and len(c[k])==3 and all(finite(v) for v in c[k]) for k in ('target','position')),'Invalid camera vector')
    need(isinstance(f['layers'],dict) and set(f['layers'])=={'buildings','water'} and all(type(v) is bool for v in f['layers'].values()),'Invalid layers')

def get_terrain():
    p=pathlib.Path.home()/'CC6_PREVIEW_R02'/'RADION_terrain_preview.glb'
    if p.exists():need(sha(p)==TERRAIN_HASH,'Existing R02 terrain hash conflict');return p
    # Explicit recovery only if prior local copy is missing. Never overwrite.
    p.parent.mkdir(parents=True,exist_ok=True);z=p.parent/'terrain.zip'
    if not z.exists():rc('copyto','drive:CC6/evidence/CC6_RADION_TERRAIN_R02.zip',str(z),'--immutable')
    need(sha(z)==R02_ZIP_HASH,'R02 archive hash mismatch')
    with zipfile.ZipFile(z) as f, p.open('xb') as out:out.write(f.read('RADION_terrain_preview.glb'))
    need(sha(p)==TERRAIN_HASH,'Recovered terrain hash mismatch');return p

def preflight():
    global TERRAIN,LOCK
    need(EVIDENCE.parent.is_dir() and shutil.which('rclone'),'Missing CC6 root or rclone')
    need(shutil.disk_usage(EVIDENCE.parent).free>=30_200_000_000 and shutil.disk_usage(ROOT).free>=30_200_000_000,'Insufficient 30 GB reserve plus 200 MB staging')
    for name,h in FILES.items():need(sha(ASSET_ROOT/name)==h,name+' asset hash mismatch')
    TERRAIN=get_terrain();d=ASSET_ROOT/'vendor';d.mkdir(exist_ok=True);lock=d/'manifest.json'
    if lock.exists():
        LOCK=json.loads(lock.read_text());need(LOCK['version']==VERSION and set(LOCK['files'])<=set(VENDOR),'Vendor version/manifest conflict')
        for name,rec in LOCK['files'].items():need(sha(d/name)==rec['sha256'] and rec['url']==VENDOR_URL+VENDOR[name],'Vendor file conflict: '+name)
    else:LOCK={'version':VERSION,'files':{}}
    for name,rel in VENDOR.items():
        if name in LOCK['files']:continue
        target=d/name;url=VENDOR_URL+rel;print('Vendor preflight:',name,flush=True)
        if target.exists():raise ValueError('Unverified partial vendor file; preserve it under a different name before retry: '+str(target))
        req=urllib.request.Request(url,headers={'User-Agent':'CC6-R03/1'})
        fd,tmp=tempfile.mkstemp(prefix='.'+name+'.',dir=d)
        try:
            with os.fdopen(fd,'wb') as out,urllib.request.urlopen(req,timeout=45) as r:
                end=urllib.parse.urlparse(r.geturl());need(end.scheme=='https' and end.netloc=='cdn.babylonjs.com','Unexpected dependency redirect');n=0
                while True:
                    b=r.read(65536)
                    if not b:break
                    n+=len(b);need(n<=32*1024*1024,'Dependency exceeds 32 MiB');out.write(b)
            p=pathlib.Path(tmp)
            with p.open('rb') as f:first=f.read(64)
            need(n>100 and (first.startswith(b'\x00asm') if name.endswith('.wasm') else not first.lstrip().startswith(b'<')),'Invalid dependency payload')
            publish_new(p,target);LOCK['files'][name]={'url':url,'bytes':n,'sha256':sha(target)}
            fd,receipt=tempfile.mkstemp(prefix='.manifest.',dir=d)
            try:
                with os.fdopen(fd,'w') as f:json.dump(LOCK,f,indent=2)
                os.replace(receipt,lock)
            finally:
                if os.path.exists(receipt):os.unlink(receipt)
        finally:os.unlink(tmp)
    print('Local dependencies ready, asset hashes verified; no external runtime requests.',flush=True)

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT),**kw)
    def end_headers(self):
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; worker-src 'self' blob:; object-src 'none'")
        self.send_header('Cache-Control','no-store');super().end_headers()
    def translate_path(self,path):
        if path=='/RADION_terrain_preview.glb':return str(TERRAIN)
        if path in ('/buildings.glb','/water.glb') or path.startswith('/vendor/'):return str(ASSET_ROOT/path.lstrip('/'))
        return super().translate_path(path)
    def do_GET(self):
        if self.path=='/health':
            self.reply(200,{'revision':REVISION,'code_sha256':code_hashes(),'port':self.server.server_port});return
        allowed={'/','/index.html','/style.css','/app.js','/RADION_terrain_preview.glb','/buildings.glb','/water.glb'}|{'/vendor/'+k for k in VENDOR}
        if self.path not in allowed:self.send_error(404);return
        if self.path=='/':self.path='/index.html'
        super().do_GET()
    def reply(self,status,data):
        raw=json.dumps(data).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_POST(self):
        try:
            need(self.path in ('/evidence','/retry') and self.headers.get('Origin') in (f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}'),'Invalid origin');n=int(self.headers.get('Content-Length','0'));need(0<n<=20_000_000,'Invalid body length');data=json.loads(self.rfile.read(n));
            if self.path=='/retry':
                self.reply(200,{'file':data['file'],'backup':retry_feedback(data['file'])});return
            r=data['report'];need(r['schema']==1 and r['stage']=='CC6 Babylon native R03' and r['backend'] in ('webgpu','webgl2'),'Invalid report');validate_feedback(r.get('feedback'));need(r.get('feedback') is None or (r.get('status')=='PASS' and data.get('screenshot')),'Feedback requires visible successful scene and screenshot');EVIDENCE.mkdir(exist_ok=True);need(shutil.disk_usage(EVIDENCE).free>=30_100_000_000,'Insufficient reserve')
            stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8];p=EVIDENCE/('CC6_BABYLON_R03D_'+('FEEDBACK_' if r.get('feedback') is not None else '')+r['backend']+'_'+stamp+'.json.gz');r['asset_sha256']={**FILES,'terrain':sha(TERRAIN)};r['vendor']=LOCK;r['code_sha256']=code_hashes();r['ui_revision']=REVISION;files=[]
            if data.get('screenshot'):
                s=data['screenshot'];need(s.startswith('data:image/png;base64,'),'Bad screenshot');raw=base64.b64decode(s.split(',',1)[1],validate=True);need(raw.startswith(b'\x89PNG\r\n\x1a\n'),'Bad PNG');png=p.with_name(p.name[:-8]+'.png');png.write_bytes(raw);r['screenshot_sha256']=sha(png);files.append(png)
            with gzip.open(p,'xt',encoding='utf-8') as f:json.dump(r,f,ensure_ascii=False,allow_nan=False)
            files.append(p);backup=backup_files(files)
            self.reply(200,{'file':p.name,'backup':backup})
        except Exception as e:self.reply(400,{'error':str(e)})

if __name__=='__main__':
    try:
        preflight();server,port=open_server()
        url=f'http://127.0.0.1:{port}/';print('CC6 Babylon R03D: '+url,flush=True)
        if shutil.which('termux-open-url'):subprocess.Popen(['termux-open-url',url])
        if server is not None:server.serve_forever()
    except Exception as e:
        print('HOLD:',e,file=sys.stderr,flush=True)
        try:
            EVIDENCE.mkdir(exist_ok=True);p=EVIDENCE/('CC6_BABYLON_R03D_PREFLIGHT_'+uuid.uuid4().hex[:8]+'.json.gz')
            with gzip.open(p,'xt',encoding='utf-8') as f:json.dump({'stage':'R03 local dependency/server preflight','status':'INCONCLUSIVE','version':VERSION,'error':str(e),'vendor':LOCK,'script_sha256':sha(__file__)},f)
            rc('copyto',str(p),'drive:CC6/evidence/'+p.name,'--immutable');print('Preflight evidence:',p,flush=True)
        except Exception as e2:print('Evidence backup failed:',e2,file=sys.stderr,flush=True)
        sys.exit(1)
