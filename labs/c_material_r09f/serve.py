"""Private isolated R09F A/B runner; explicit restoration, loopback only."""
import argparse,base64,datetime,hashlib,http.server,io,json,pathlib,re,shutil,struct,subprocess,sys,threading,time,urllib.request,uuid,zipfile
ROOT=pathlib.Path(__file__).resolve().parent
DATA=pathlib.Path('/storage/emulated/0/Documents/CC6')
VENDOR=pathlib.Path.home()/'CC6_BABYLON_R03/vendor'
ASSETS={
 'a':('CC6_R09F_C_FIXTURE_CPU_R01.zip','d88777008dc0d028d56221b0487d8ea5773700090fc8a3b0a911e4848367b369','C_fixture_buildings.glb','75ee3367c41d78845945a4a490fd7c70ebb40216468a2d566c9fd433fc668be9'),
 'b':('CC6_R09F_C_MATERIAL_R01.zip','a048f9d28ed915100bb02161de98f8398880f93f62a1ad46ac983e6775d6a5c5','C_fixture_materials.glb','fb4fe3fa665eaf4af3c388321025d04c68dfaa17f03c6f6f240172d1b41e32d6')}
DEPENDENCIES={"babylon.js":"d252dd1d16e568d1194273179c227341c602e5be3536eb84e118b160d72883a0","babylonjs.loaders.min.js":"54569c5373c3834e8d94c62a25d0390d2d513266101b7b41c07b60944ccba88c","glslang.js":"c3a3c2a47284b16b60293fa08a5842fbe8689ac617edc857ab6cb8134a590db4","glslang.wasm":"d79453e0803ebcdf3753c6b1d8d51543b52fed96f7f0d4aec94acd847e225169","twgsl.js":"b4f1f66263b801210f955f74aa71f1939be647ce0fd80ea5befd12a78499d5ff","twgsl.wasm":"a434c2decdbb38caadf5f486d806384a1543554828c983c77922b2d92579914c"}
TERRAIN='ef08656f701a0d801010d773fc971f2f0abd8f48da0b1b84c1465e59ca33d54e'
FILES={'index.html':'text/html; charset=utf-8','style.css':'text/css','app.js':'text/javascript','terrain.json':'application/json'}
LOCK=threading.Lock()
def need(x,msg):
    if not x:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def rc(*args):
    return subprocess.run(['rclone',*args,'--contimeout','15s','--timeout','45s','--retries','1'],check=True,capture_output=True,timeout=100).stdout
def battery():
    r=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),status='NOT_RUN')
    if shutil.which('termux-battery-status'):
        try:
            d=json.loads(subprocess.check_output(['termux-battery-status'],timeout=5))
            r.update(status='PASS',battery={k:d.get(k) for k in ('temperature','percentage','status','plugged','health')})
        except Exception as e:r.update(status='INCONCLUSIVE',error=str(e))
    return r
def space():
    need(shutil.disk_usage(DATA).free>=30_100_000_000,'30 GB reserve + 100 MB tijdelijk vereist')
def read_asset(path,key):
    name,h,member,glb=ASSETS[key];b=path.read_bytes();need(sha(b)==h,'Archief hash '+name)
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        need(z.testzip() is None,'ZIP CRC '+name);raw=z.read(member)
    need(sha(raw)==glb and raw[:4]==b'glTF','GLB hash '+name);return raw
def preflight():
    need(DATA.is_dir(),'CC6 assetroot ontbreekt');space()
    for name,h in DEPENDENCIES.items():need(sha((VENDOR/name).read_bytes())==h,'Babylon dependency '+name)
    need(sha((ROOT/'terrain.json').read_bytes())==TERRAIN,'terrein hash')
    cache=DATA/'derived'/'background_fixture_r09f';cache.mkdir(parents=True,exist_ok=True)
    data={}
    for k,(name,h,*_) in ASSETS.items():
        p=cache/name
        if not p.exists():
            possible=[DATA/'evidence'/name,pathlib.Path('/storage/emulated/0/Download')/name]
            match=next((x for x in possible if x.is_file() and sha(x.read_bytes())==h),None)
            if match:p=match
            else:
                partial=cache/(name+'.partial')
                if not partial.exists() or sha(partial.read_bytes())!=h:
                    need(not partial.exists(),'Afwijkende partial behouden: '+str(partial))
                    print('Herstel '+name,flush=True);rc('copyto','drive:CC6/evidence/'+name,str(partial))
                need(sha(partial.read_bytes())==h and not p.exists(),'Herstel hash/conflict '+name)
                partial.rename(p)
        print('Controle '+name,flush=True);data[k]=read_asset(p,k)
    return data
def parse_frames(d):
    need(type(d)==dict and set(d)<=set(k+'_'+v for k in 'AB' for v in ('high','oblique','low')),'frames keys')
    result={}
    for name,s in d.items():
        need(isinstance(s,str) and s.startswith('data:image/png;base64,'),'PNG type')
        b=base64.b64decode(s.split(',',1)[1],validate=True)
        need(len(b)>100 and b[:8]==b'\x89PNG\r\n\x1a\n' and b[12:16]==b'IHDR' and struct.unpack('>II',b[16:24])==(960,720) and b[-12:]==b'\x00\x00\x00\x00IEND\xaeB\x60\x82','PNG validity/dimensions')
        result[name+'.png']=b
    return result
def validate_report(r,frames):
    need(r['revision']=='R09F_C_AB_R01' and r['backend']=='webgpu' and r['dimensions']==[960,720],'report contract')
    need(r['status'] in ('PASS','INCONCLUSIVE'),'status')
    if r['status']=='PASS':
        need(r['version']=='9.40.0' and r['secureContext'] is True and r['probe']['status']=='PASS' and not r['errors'],'environment')
        need(len(frames)==6 and set(r['variants'])=={'A','B'},'six images required')
        for v in r['variants'].values():need(v['status']=='PASS' and v['triangles']==22556 and set(v['views'])=={'high','oblique','low'} and len(v['motion_cpu_submit_ms'])==12,'variant proof')
def record(d):
    space();r=d['report'];frames=parse_frames(d['frames']);validate_report(r,frames)
    codes={n:sha((ROOT/n).read_bytes()) for n in [*FILES,'serve.py']}
    proof=dict(git=GIT,code=codes,assets={k:{'archive':a[1],'glb':a[3]} for k,a in ASSETS.items()},vendor=DEPENDENCIES,after=battery(),python=sys.version,report=r,images={n:sha(b) for n,b in frames.items()},limitations='Isolated A/B, provisional diagnostic lighting and sparse DTM, no final world or physical ground acceptance. Accu temperature only; CPU submit and frame intervals not GPU render time.')
    name='CC6_R09F_C_AB_'+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_'+uuid.uuid4().hex[:8]+'.zip'
    folder=DATA/'evidence';folder.mkdir(exist_ok=True);p=folder/name
    with zipfile.ZipFile(p,'x',zipfile.ZIP_DEFLATED) as z:
        z.writestr('native.json',json.dumps(proof,allow_nan=False,indent=2))
        for n,b in frames.items():z.writestr(n,b)
    with zipfile.ZipFile(p) as z:need(z.testzip() is None,'proof CRC')
    report_hash=sha(p.read_bytes());backup='INCONCLUSIVE'
    try:
        remote='drive:CC6/evidence/'+name;rc('copyto',str(p),remote,'--immutable')
        need(sha(rc('cat',remote))==report_hash,'Drive readback hash');backup='PASS'
    except Exception as exc:backup='INCONCLUSIVE: '+str(exc)[:300]
    print('Bewijs '+str(p)+' · Drive '+backup,flush=True)
    return dict(file=name,backup=backup,sha256=report_hash)
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def send(self,b,kind='application/json',status=200):
        if not isinstance(b,bytes):b=json.dumps(b).encode()
        self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(b)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self' blob:; img-src 'self' data: blob:; style-src 'self'; object-src 'none'; base-uri 'none'");self.end_headers();self.wfile.write(b)
    def do_GET(self):
        try:
            p=self.path
            if p=='/health':return self.send(dict(revision='R09F_C_AB_R01',git=GIT))
            if p=='/battery':return self.send(battery())
            if p in ('/a.glb','/b.glb'):return self.send(ASSET_BYTES[p[1]],'model/gltf-binary')
            name='index.html' if p=='/' else p[1:]
            if name in FILES:return self.send((ROOT/name).read_bytes(),FILES[name])
            if name.startswith('vendor/') and name[7:] in DEPENDENCIES:
                return self.send((VENDOR/name[7:]).read_bytes(),'application/wasm' if name.endswith('.wasm') else 'text/javascript')
            self.send({'error':'not found'},status=404)
        except Exception as e:self.send({'error':str(e)},status=500)
    def do_POST(self):
        if self.path!='/record':return self.send({'error':'not found'},status=404)
        if not LOCK.acquire(False):return self.send({'error':'busy'},status=409)
        try:
            need(self.headers.get('Origin')=='http://127.0.0.1:'+str(self.server.server_port),'origin')
            need(self.headers.get('Content-Type')=='application/json','content type')
            n=int(self.headers.get('Content-Length','0'));need(0<n<=48*1024*1024,'body size')
            self.connection.settimeout(30);self.send(record(json.loads(self.rfile.read(n))))
        except Exception as e:self.send({'error':str(e)},status=400)
        finally:LOCK.release()
def main():
    global GIT,ASSET_BYTES
    p=argparse.ArgumentParser();p.add_argument('--git',required=True);a=p.parse_args()
    need(re.fullmatch('[a-f0-9]{40}',a.git),'pinned Git revision');GIT=a.git
    print('CC6 R09F · controle lokale bestanden',flush=True);ASSET_BYTES=preflight()
    with http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        url='http://127.0.0.1:'+str(server.server_port)+'/'
        threading.Thread(target=server.serve_forever,daemon=True).start()
        with urllib.request.urlopen(url+'health',timeout=5) as f:need(json.load(f)['git']==GIT,'health')
        with urllib.request.urlopen(url,timeout=5) as f:need(f.read()==(ROOT/'index.html').read_bytes(),'HTML')
        print('Open Chrome: '+url,flush=True)
        if shutil.which('termux-open-url'):subprocess.Popen(['termux-open-url',url])
        try:threading.Event().wait()
        except KeyboardInterrupt:server.shutdown()
if __name__=='__main__':main()
