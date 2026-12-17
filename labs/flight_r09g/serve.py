"""CC6 R09G assembled flight. Reuses pinned R09E server and geometry unchanged."""
import argparse, base64, datetime, hashlib, http.server, importlib.util, json, os, pathlib, re, shutil, struct, subprocess, sys, threading, time, urllib.request, uuid, zipfile
ROOT=pathlib.Path(__file__).resolve().parent
BASE=ROOT.parent/'babylon_geo_r09e'
BASE_PINS={'app.js':'ef7a77825077ded4c3281e73ce8b0cbd61392cc3fe025a89bf6795f9432689e6','serve.py':'e2e23ba42915ce5b9ed6b2cbbd6ad10726b06cf28e74fb52554ddb3855ae6589'}
ARCHIVE='CC6_R09G_FLIGHT_ASSETS_R02.zip'
DIGEST='a0a655073d24683e3fdc229776f78c14fcaabaa56fc354694a80398385f3f973'
def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
for n,h in BASE_PINS.items():need(sha(BASE/n)==h,'R09E code pin '+n)
spec=importlib.util.spec_from_file_location('r09e_base',BASE/'serve.py')
base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
STORE=base.EVIDENCE.parent/'derived/geodata/R09G'/ARCHIVE
DOWNLOAD=pathlib.Path('/storage/emulated/0/Download')
FILES=('C.glb','D.glb','E.glb','F.glb','city.glb','gap.glb')
LOCK=threading.Lock()
GIT=None
REPORT=None
def geometry():
    src=(BASE/'app.js').read_text()
    return (src[src.index('function submittedFrame('):src.index('const TEST_VIEWS=')]+src[src.index('function worldZone('):src.index('async function inspectView(')]).encode()
def code_hashes():
    return {**BASE_PINS,**{'flight/'+n:sha(ROOT/n) for n in ('app.js','route.js','index.html','style.css','serve.py')},'world_geometry.js':hashlib.sha256(geometry()).hexdigest()}
def validate_bundle(p):
    need(sha(p)==DIGEST,'R09G bundle SHA256')
    with zipfile.ZipFile(p) as z:
        need(sorted(z.namelist())==sorted(['report.json',*FILES]),'R09G members')
        need(z.testzip() is None,'R09G CRC')
        r=json.loads(z.read('report.json'))
        for n in FILES:
            data=z.read(n);f=r['files'][n];need(len(data)==f['bytes'] and hashlib.sha256(data).hexdigest()==f['sha256'],n)
        need(len(r['BGT_tiles_sha256'])==49,'source tile hashes')
    return r
def prepare():
    global REPORT
    base.EVIDENCE.parent.mkdir(parents=True,exist_ok=True)
    base.preflight()
    STORE.parent.mkdir(parents=True,exist_ok=True)
    if not STORE.exists():
        p=STORE.with_suffix('.partial')
        print('R09G · stadsuitbreiding, C/D/E en horizon 30 MB herstellen',flush=True)
        if not p.exists() or sha(p)!=DIGEST:base.rc('copyto','drive:CC6/evidence/'+ARCHIVE,str(p))
        REPORT=validate_bundle(p);need(not STORE.exists(),'Doelconflict');p.rename(STORE)
    else:REPORT=validate_bundle(STORE)
    DOWNLOAD.mkdir(parents=True,exist_ok=True)
def upload(p):
    for attempt in range(2):
        try:
            status=base.backup_files([p]);need(status=='PASS',status)
            remote='drive:CC6/evidence/'+p.name
            raw=base.rc('cat',remote);need(hashlib.sha256(raw).hexdigest()==sha(p),'Drive readback SHA256')
            print('Drive SHA256 PASS · '+p.name,flush=True)
            return 'PASS'
        except Exception as e:
            print('Drive poging '+str(attempt+1)+' · '+str(e),flush=True)
            result='INCONCLUSIVE: '+str(e)
    return result
def validate_image(uri):
    need(isinstance(uri,str) and uri.startswith('data:image/png;base64,'),'PNG data')
    raw=base64.b64decode(uri.split(',',1)[1],validate=True)
    need(raw.startswith(b'\x89PNG\r\n\x1a\n') and raw[12:16]==b'IHDR','PNG header')
    need(struct.unpack_from('>II',raw,16)==(960,720),'PNG size')
    return raw
def record(r):
    need(r['revision']=='R09G' and r['backend']=='webgpu','revision/backend')
    need(r['status'] in ('PASS','INCONCLUSIVE'),'status')
    frames=r.pop('frames',{})
    need(all(k in {'frame1','frame2','frame3','frame4','frame5'} for k in frames),'frames')
    files={k+'.png':validate_image(v) for k,v in frames.items()}
    if r['status']=='PASS':
        need(r['asset']==base.DIGEST and r['overlay']==base.OVERLAY and r['bundle']==DIGEST and r['version']==base.VERSION,'pins')
        need(not r['errors'] and r['primitive_probe']['visible']=='PASS' and r['primitive_probe']['readback_status']=='PASS','GPU probe')
        need(r['quality']['mode']=='high' and r['quality']['width']==960 and r['quality']['height']==720,'quality')
        need(set(r['assets'])=={'world.glb',*FILES},'assets')
        for n in FILES:need(r['assets'][n]['triangles']==REPORT['files'][n]['triangles'],n)
        need(len(frames)==5 and set(r['views'])==set(frames),'five views')
        for k,t in zip(('frame1','frame2','frame3','frame4','frame5'),(0,52.15,70,90,110)):
            v=r['views'][k];need(abs(v['t']-t)<.001 and v['width']==960 and v['height']==720,'timing/dimensions')
            for q in ('canvas','readback'):need(v[q]['different']>1000 and v[q]['opaque']>v[q]['sampled']*.5,'pixel evidence')
    result={'revision':'R09G','git':GIT,'code':code_hashes(),'bundle':DIGEST,'native_scope':'load and pixels only; visual acceptance NOT_RUN','report':r,'battery_after':base.battery(),'sensors':base.sensors()}
    result['frame_sha256']={n:hashlib.sha256(b).hexdigest() for n,b in files.items()}
    files['report.json']=json.dumps(result,allow_nan=False,indent=2).encode()
    name='CC6_R09G_FLIGHT_'+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_'+uuid.uuid4().hex[:8]+'.zip'
    path=DOWNLOAD/name
    with zipfile.ZipFile(path,'x',zipfile.ZIP_DEFLATED) as z:
        for n,b in files.items():z.writestr(n,b)
    with zipfile.ZipFile(path) as z:need(z.testzip() is None,'evidence CRC')
    print('Bewijs lokaal · '+str(path)+' · SHA256 '+sha(path),flush=True)
    return {'file':name,'backup':upload(path)}
class Handler(base.Handler):
    def do_GET(self):
        if self.headers.get('Host')!=self.host():return self.send({},status=403)
        k=self.path[1:] or 'index.html'
        if k=='health':return self.send({'revision':'R09G','git':GIT,'bundle':DIGEST,'code':code_hashes()})
        if k=='flight.json':return self.send({'bundle':DIGEST,**REPORT})
        if k=='world_geometry.js':return self.send(geometry(),'text/javascript')
        if k in FILES:
            # Stream archive member rather than holding all 65 MB in memory.
            with zipfile.ZipFile(STORE) as z,z.open(k) as f:
                self.send_response(200);self.send_header('Content-Type','model/gltf-binary');self.send_header('Content-Length',str(z.getinfo(k).file_size));self.send_header('Cache-Control','no-store');self.end_headers();shutil.copyfileobj(f,self.wfile,1024*1024)
            return
        if k in ('index.html','app.js','route.js','style.css'):
            return self.send((ROOT/k).read_bytes(),{'.js':'text/javascript','.css':'text/css','.html':'text/html'}[pathlib.Path(k).suffix])
        return super().do_GET()
    def do_POST(self):
        if self.headers.get('Host')!=self.host() or self.headers.get('Origin')!='http://'+self.host():return self.send({},status=403)
        try:
            n=int(self.headers.get('Content-Length','0'));need(0<n<=48_000_000 and self.headers.get('Content-Type')=='application/json','size/type');self.connection.settimeout(45)
            data=json.loads(self.rfile.read(n))
            if self.path=='/progress':
                s=data['step'];need(isinstance(s,str) and len(s)<=1000,'step');print(time.strftime('%H:%M:%S')+' · '+s,flush=True);return self.send({'ok':True})
            if self.path=='/battery':return self.send(base.battery())
            if self.path not in ('/record','/retry'):return self.send({},status=404)
            if not LOCK.acquire(False):return self.send({'error':'busy'},status=409)
            try:
                if self.path=='/record':result=record(data)
                else:
                    name=data['file'];need(re.fullmatch(r'CC6_R09G_FLIGHT_\d{8}T\d{6}Z_[0-9a-f]{8}\.zip',name),'filename')
                    p=DOWNLOAD/name;need(p.is_file() and not p.is_symlink(),'missing');result={'file':name,'backup':upload(p)}
                return self.send(result)
            finally:LOCK.release()
        except Exception as e:return self.send({'error':str(e)},status=400)
    def log_message(self,format,*args):
        if self.path not in ('/progress','/battery'):super().log_message(format,*args)
def main():
    global GIT
    p=argparse.ArgumentParser();p.add_argument('--git',required=True);a=p.parse_args();need(re.fullmatch('[a-f0-9]{40}',a.git),'pinned Git revision');GIT=a.git
    print('CC6 R09G · bestanden, hashes en GPU afhankelijkheden controleren',flush=True);prepare()
    with http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        url='http://127.0.0.1:'+str(server.server_port)+'/'
        threading.Thread(target=server.serve_forever,daemon=True).start()
        with urllib.request.urlopen(url+'health',timeout=5) as f:need(json.load(f)['code']==code_hashes(),'health')
        print('Open in Chrome: '+url,flush=True)
        opened=False
        if shutil.which('am'):
            try:
                r=subprocess.run(['am','start','-a','android.intent.action.VIEW','-d',url,'-p','com.android.chrome'],capture_output=True,timeout=10);opened=r.returncode==0 and b'Error' not in r.stdout+r.stderr
            except Exception:pass
        if not opened and shutil.which('termux-open-url'):subprocess.Popen(['termux-open-url',url])
        try:threading.Event().wait()
        except KeyboardInterrupt:server.shutdown()
if __name__=='__main__':main()
