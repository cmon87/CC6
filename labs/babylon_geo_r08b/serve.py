"""CC6 R08B. Offline loopback server and explicit archive restore."""
import base64, datetime, gzip, hashlib, http.server, json, math, os, errno, re, pathlib, shutil, subprocess, sys, tempfile, urllib.request, urllib.parse, uuid, zipfile
ROOT=pathlib.Path(__file__).resolve().parent
ASSET_ROOT=pathlib.Path.home()/'CC6_BABYLON_R03'
REVISION='R08B'
EVIDENCE=pathlib.Path('/storage/emulated/0/Documents/CC6/evidence')
PORT=8824; VERSION='9.40.0'
def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def rc(*args):
    p=subprocess.run(['rclone',*args,'--contimeout','15s','--timeout','45s','--retries','1'],check=True,capture_output=True,timeout=180);return p.stdout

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

import threading, time
VENDOR={"babylon.js":"d252dd1d16e568d1194273179c227341c602e5be3536eb84e118b160d72883a0","babylonjs.loaders.min.js":"54569c5373c3834e8d94c62a25d0390d2d513266101b7b41c07b60944ccba88c","glslang.js":"c3a3c2a47284b16b60293fa08a5842fbe8689ac617edc857ab6cb8134a590db4","glslang.wasm":"d79453e0803ebcdf3753c6b1d8d51543b52fed96f7f0d4aec94acd847e225169","twgsl.js":"b4f1f66263b801210f955f74aa71f1939be647ce0fd80ea5befd12a78499d5ff","twgsl.wasm":"a434c2decdbb38caadf5f486d806384a1543554828c983c77922b2d92579914c"}
WORLD='CC6_R08_WORLD_ac63d6bba417.zip'
DIGEST='ac63d6bba4179215ff3b67a93defaf96c922b358425463049df95cb92daf250b'
ASSET=EVIDENCE.parent/'derived/geodata/R08'/WORLD
EXTRA=ASSET.parent.parent/'R08A'/'CC6_R08A_LAYERS_ccb1e41b3770.zip'
OVERLAY='ccb1e41b3770c6555d29900a24914f0b0a5dd8530a2c188f076300784e969d57'
MEMBERS={'layers.json': '7dff9f079697c1275a57557b237abb425659074a8c6ef0a34e6204d3a6c51871', 'atlas.png': 'f576aba50b8f72d9f9e631659534986821bd75a235c4f2b562608bee9e7bdfca', 'near.bin': '4561ad09098801e2ede31ff78136b4bdd467877a12b8f1a3490d5013ce6b117a'}
LOCK=threading.Lock()
def check_space(folder):
    need(shutil.disk_usage(folder).free>=30000000000+200_000_000,'30 GB reserve + 200 MB staging required')
def restore_base():
    check_space(EVIDENCE.parent)
    if ASSET.exists():
        need(sha(ASSET)==DIGEST,'Bestaand R08 bestand wijkt af, behouden')
        return
    ASSET.parent.mkdir(parents=True,exist_ok=True)
    tmp=ASSET.with_suffix('.partial')
    print('R08 wereld herstellen, 18,03 MB',flush=True)
    if not tmp.exists() or sha(tmp)!=DIGEST:
        rc('copyto','drive:CC6/evidence/'+WORLD,str(tmp))
    need(sha(tmp)==DIGEST and not ASSET.exists(),'R08 herstelhash of doelconflict')
    tmp.rename(ASSET)
def restore():
    restore_base()
    check_space(EVIDENCE.parent)
    if EXTRA.exists():
        need(sha(EXTRA)==OVERLAY,'Bestaande laag wijkt af, behouden')
        return
    EXTRA.parent.mkdir(parents=True,exist_ok=True)
    tmp=EXTRA.with_suffix('.partial')
    print('R08B · winter en infrastructuur laden, 5,76 MB',flush=True)
    if not tmp.exists() or sha(tmp)!=OVERLAY:
        rc('copyto','drive:CC6/evidence/'+EXTRA.name,str(tmp))
    need(sha(tmp)==OVERLAY and not EXTRA.exists(),'R08B herstelhash of doelconflict')
    tmp.rename(EXTRA)
def preflight():
    global REPORT
    restore()
    check_space(EVIDENCE.parent)
    need(ASSET.is_file() and sha(ASSET)==DIGEST,'R08 archive missing or changed')
    need(EXTRA.is_file() and sha(EXTRA)==OVERLAY,'R08B archive missing or changed')
    with zipfile.ZipFile(EXTRA) as z:
        need(sorted(z.namelist())==sorted(MEMBERS),'R08B members')
        for n,h in MEMBERS.items():need(hashlib.sha256(z.read(n)).hexdigest()==h,n)
    for n,h in VENDOR.items():need(sha(ASSET_ROOT/'vendor'/n)==h,'Babylon dependency mismatch '+n)
    with zipfile.ZipFile(ASSET) as z:
        REPORT=json.loads(z.read('report.json'))
        for name,f in REPORT['files'].items():need(hashlib.sha256(z.read(name)).hexdigest()==f['sha256'],name)
    need(REPORT['bbox_rd']==[113000,481000,120000,488000] and REPORT['terrain']['cores']==104,'world contract')
    EVIDENCE.mkdir(exist_ok=True)
def battery():
    result={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':'NOT_RUN'}
    if shutil.which('termux-battery-status'):
        try:
            d=json.loads(subprocess.check_output(['termux-battery-status'],timeout=5))
            result.update(status='PASS',battery={k:d.get(k) for k in ('temperature','percentage','status','plugged','health')})
        except Exception as e:result.update(status='INCONCLUSIVE',error=str(e))
    return result
def sensors():
    if not shutil.which('termux-sensor'):return {'status':'NOT_RUN'}
    try:
        names=json.loads(subprocess.check_output(['termux-sensor','-l'],timeout=5))
        return dict(status='PASS',available=names)
    except Exception as e:return dict(status='INCONCLUSIVE',error=str(e))
def record(data):
    check_space(EVIDENCE)
    reports=data['reports']
    need(1<=len(reports)<=2 and len({r['backend'] for r in reports})==len(reports),'backend batch')
    files={}
    for r in reports:
        b=r['backend'];need(b in ('webgpu','webgl2') and r['stage']=='CC6 R08B','report')
        validate_feedback(r.get('feedback'))
        frames=r.pop('frames',{})
        if r['status']=='PASS':
            need(r.get('overlay')==OVERLAY and r.get('asset')==DIGEST and r.get('version')==VERSION and r.get('meshes')==REPORT['triangles'],'asset/version mismatch')
        if r['status']=='PASS' and not r.get('manual_view'):
            need(r['overlay_geometry']['counts']['spot']==226 and sum(r['overlay_geometry']['placed'].values())==40657,'lamp count')
            need(r['views']['groen']['vegetation']['near']>0 and r['views']['louwes']['inFrame']['Overspanning']>0 and r['views']['spots']['inFrame']['Grondspot']>0,'critical views')
            need(sorted(r['views'])==sorted(frames) and sorted(frames)==['circle','groen','high','louwes','low','reveal','spots'] and r['primitive_probe']['visible']=='PASS','missing views/probe')
        for view,img in frames.items():
            need(view in ('high','reveal','low','circle','louwes','groen','spots','manual') and img.startswith('data:image/jpeg;base64,'),'view')
            raw=base64.b64decode(img.split(',',1)[1],validate=True)
            need(raw.startswith(b'\xff\xd8') and raw.endswith(b'\xff\xd9'),'JPEG')
            files[b+'_'+view+'.jpg']=raw
    ref=ROOT.name
    need(re.fullmatch('[a-f0-9]{40}',ref),'Run pinned release')
    result=dict(revision=REVISION,git=ref,code=code_hashes(),asset=DIGEST,overlay=OVERLAY,vendor=VENDOR,rollback='R07E',python=sys.version,after=battery(),sensors=sensors(),reports=reports)
    files['native.json']=json.dumps(result,allow_nan=False).encode()
    name='CC6_R08B_NATIVE_'+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_'+uuid.uuid4().hex[:8]+'.zip'
    path=EVIDENCE/name
    with zipfile.ZipFile(path,'x') as z:
        for n,b in files.items():z.writestr(n,b)
    with zipfile.ZipFile(path) as z:need(z.testzip() is None,'proof CRC')
    status=backup_files([path])
    if status=='PASS':path.unlink()
    return {'file':name,'backup':status}
class Handler(http.server.BaseHTTPRequestHandler):
    def send(self,b,kind='application/json',status=200):
        if not isinstance(b,bytes):b=json.dumps(b).encode()
        self.send_response(status)
        self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(len(b)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; worker-src 'self' blob:; frame-ancestors 'none'")
        self.end_headers();self.wfile.write(b)
    def host(self):return '127.0.0.1:'+str(self.server.server_port)
    def do_GET(self):
        if self.headers.get('Host')!=self.host():return self.send({},status=403)
        k=self.path[1:] or 'index.html'
        if k=='health':return self.send(dict(revision=REVISION,code_sha256=code_hashes(),port=self.server.server_port))
        if k=='world.json':return self.send(dict(asset=DIGEST,overlay=OVERLAY,triangles=REPORT['triangles'],instances=REPORT['placements']['counts'],files=REPORT['files']))
        if k in MEMBERS:
            with zipfile.ZipFile(EXTRA) as z:return self.send(z.read(k),{'layers.json':'application/json','atlas.png':'image/png','near.bin':'application/octet-stream'}[k])
        if k in ('world.glb','instances.json'):
            with zipfile.ZipFile(ASSET) as z:return self.send(z.read(k),'model/gltf-binary' if k.endswith('glb') else 'application/json')
        if k in ('index.html','app.js','style.css'):p=ROOT/k
        elif k in {'vendor/'+n for n in VENDOR}:p=ASSET_ROOT/k
        else:return self.send({},status=404)
        self.send(p.read_bytes(),{'.js':'text/javascript','.wasm':'application/wasm','.css':'text/css','.html':'text/html'}[p.suffix])
    def do_POST(self):
        if self.headers.get('Host')!=self.host() or self.headers.get('Origin')!='http://'+self.host():return self.send({},status=403)
        if self.path not in ('/evidence','/retry','/battery'):return self.send({},status=404)
        if not LOCK.acquire(False):return self.send({'error':'busy'},status=409)
        try:
            self.connection.settimeout(30)
            n=int(self.headers.get('Content-Length','0'))
            need(self.headers.get('Content-Type')=='application/json' and 0<n<=48_000_000,'size/type')
            data=json.loads(self.rfile.read(n))
            if self.path=='/battery':result=battery()
            elif self.path=='/retry':
                name=data['file'];need(re.fullmatch(r'CC6_R08B_NATIVE_\d{8}T\d{6}Z_[0-9a-f]{8}\.zip',name),'name')
                p=EVIDENCE/name;need(p.is_file() and not p.is_symlink(),'missing')
                status=backup_files([p])
                if status=='PASS':p.unlink()
                result={'file':name,'backup':status}
            else:result=record(data)
            self.send(result)
        except Exception as e:self.send({'error':str(e)},status=400)
        finally:LOCK.release()
if __name__=='__main__':
    print('CC6 R08B · lokale controle',flush=True)
    restore();preflight()
    with http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        url='http://127.0.0.1:'+str(server.server_port)+'/'
        threading.Thread(target=server.serve_forever,daemon=True).start()
        with urllib.request.urlopen(url+'health',timeout=5) as f:need(json.load(f)['code_sha256']==code_hashes(),'health')
        with urllib.request.urlopen(url,timeout=5) as f:need(f.read()==(ROOT/'index.html').read_bytes(),'html')
        print('R08B · open in Chrome:',url+'#test',flush=True)
        if shutil.which('termux-open-url'):subprocess.Popen(['termux-open-url',url+'#test'])
        try:threading.Event().wait()
        except KeyboardInterrupt:server.shutdown()
