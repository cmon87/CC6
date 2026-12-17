"""One isolated high-quality D/E WebGPU run; reuse verified C server transport."""
import argparse,base64,datetime,hashlib,http.server,importlib.util,io,json,pathlib,re,shutil,struct,subprocess,sys,tempfile,threading,time,urllib.request,uuid,zipfile
ROOT=pathlib.Path(__file__).resolve().parent;BASE=ROOT.parent/'c_material_r09f'
spec=importlib.util.spec_from_file_location('cc6_c_base',BASE/'serve.py');C=importlib.util.module_from_spec(spec);spec.loader.exec_module(C)
REV='R09F_DE_AB_R01';TRI={'DA':28376,'DB':28376,'EA':7888,'EB':3670};VIEWS=('high','oblique','low')
DA='CC6_R09F_D_HLOD_R01.zip';EA='CC6_R09F_E_HEIGHTFIELD_R01.zip';DH='bdff09fbdc5544a7ef037448b86880c76da5c97109aaebf2cabb3ac174d2e770';EH='6a71817d27aea54970102b01e5048262238312eac1d81fa226886b07ac9f7f4e'
ASSETS={'da':(DA,DH,'d_material/D_individual.glb','e4192f65133e35ede6bf1069c8043c79280a837fa55f389b8481adeed26d01bc'),'db':(DA,DH,'d_material/D_hlod.glb','3fa511550e5251da00492dc635bed3aa2b5c10428b0f79d78ea0ae915ae5ead2'),'ea':(EA,EH,'e_material/E_reference.glb','68e15364e6e3510a9faad248b8b966b0b2d113205e23b12efb0dd29557f88e4b'),'eb':(EA,EH,'e_material/E_heightfield.glb','15ae965145c1bd18189792f7e556ddc48174483ba4553e955ed81ea69a3893bb')}
TERRAIN='7cbbd7afb769b74ba1f4174f9ca2dc4b4652f10a538ffd51eed212486cfacbe0'
C.ROOT=ROOT;C.ASSETS=ASSETS;C.TERRAIN=TERRAIN
need=C.need;sha=C.sha;LOCK=threading.Lock()
DOWNLOAD=pathlib.Path('/storage/emulated/0/Download')
def check_download():
    need(DOWNLOAD.is_dir(),'Download ontbreekt: voer termux-setup-storage uit en geef toegang')
    with tempfile.NamedTemporaryFile(dir=DOWNLOAD,prefix='.cc6_write_probe_') as probe:
        probe.write(b'CC6');probe.flush()
FILES={'index.html':(ROOT/'index.html','text/html; charset=utf-8'),'style.css':(BASE/'style.css','text/css'),'app.js':(ROOT/'app.js','text/javascript'),'base.js':(BASE/'app.js','text/javascript'),'terrain.json':(ROOT/'terrain.json','application/json')}
QUALITY={'preset':'HOOG','width':960,'height':720,'samples':4,'shadowMap':2048,'fxaa':True,'bloom':True,'fog':True}
def parse_frames(d):
    need(type(d)==dict and set(d)<=set(k+'_'+v for k in TRI for v in VIEWS),'frames keys');out={}
    for name,s in d.items():
        need(isinstance(s,str) and s.startswith('data:image/png;base64,'),'PNG type');b=base64.b64decode(s.split(',',1)[1],validate=True)
        need(len(b)>100 and b[:8]==b'\x89PNG\r\n\x1a\n' and b[12:16]==b'IHDR' and struct.unpack('>II',b[16:24])==(960,720) and b[-12:]==b'\x00\x00\x00\x00IEND\xaeB\x60\x82','PNG validity/dimensions');out[name+'.png']=b
    return out
def validate_report(r,frames):
    need(r['revision']==REV and r['backend']=='webgpu' and r['dimensions']==[960,720] and r['quality']==QUALITY,'report contract')
    need(r['status'] in ('PASS','INCONCLUSIVE'),'status')
    if r['status']=='PASS':
        need(r['version']=='9.40.0' and r['secureContext'] is True and r['probe']['status']=='PASS' and not r['errors'],'environment')
        need(set(frames)=={k+'_'+v+'.png' for k in TRI for v in VIEWS} and set(r['variants'])==set(TRI),'12 images required')
        for k,v in r['variants'].items():
            need(v['status']=='PASS' and v['triangles']==TRI[k] and set(v['views'])==set(VIEWS) and len(v['motion_cpu_submit_ms'])==12,'variant proof')
            need(v['quality']=={'samples':4,'fxaa':True,'bloom':True,'shadowMap':2048,'pcf':True,'fog':True},'quality')
            for name,q in v['views'].items():
                threshold=20 if name=='low' else 1000
                need(len(q['frame_intervals_ms'])==12 and all(q[x]['different']>threshold and q[x]['opaque']>q[x]['sampled']/2 for x in ('stats','readback')),'view proof')
def record(d):
    C.space();r=d['report'];frames=parse_frames(d['frames']);validate_report(r,frames)
    proof=dict(git=GIT,code={n:sha(f.read_bytes()) for n,(f,_) in FILES.items()}|{'serve.py':sha((ROOT/'serve.py').read_bytes()),'base_serve.py':sha((BASE/'serve.py').read_bytes())},assets={k:{'archive':a[1],'glb':a[3]} for k,a in ASSETS.items()},vendor=C.DEPENDENCIES,after=C.battery(),python=sys.version,report=r,images={n:sha(b) for n,b in frames.items()},limitations='Isolated D/E diagnostics, local high/oblique and approximate RADION low view; not final lighting, route, NAP or terrain seam. Frame interval and CPU submit are not GPU time; battery temperature only.')
    folder=DOWNLOAD;name='CC6_R09F_DE_AB_'+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_'+uuid.uuid4().hex[:8]+'.zip';p=folder/name
    with zipfile.ZipFile(p,'x',zipfile.ZIP_DEFLATED) as z:
        z.writestr('native.json',json.dumps(proof,allow_nan=False,indent=2))
        for n,b in frames.items():z.writestr(n,b)
    with zipfile.ZipFile(p) as z:need(z.testzip() is None,'proof CRC')
    print('Bewijs lokaal gereed: '+str(p),flush=True)
    return upload_proof(p)
def upload_proof(p):
    need(p.parent==DOWNLOAD and re.fullmatch(r'CC6_R09F_DE_AB_[0-9]{8}T[0-9]{6}Z_[a-f0-9]{8}\.zip',p.name),'D/E bewijsnaam of map ongeldig')
    h=sha(p.read_bytes());backup='INCONCLUSIVE';remote='drive:CC6/evidence/'+p.name
    with zipfile.ZipFile(p) as z:
        need(z.testzip() is None,'proof CRC');proof=json.loads(z.read('native.json'))
        frames={n:z.read(n) for n in z.namelist() if n.endswith('.png')}
        validate_report(proof['report'],frames)
        need({n:sha(b) for n,b in frames.items()}==proof['images'],'image hashes')
        need(set(z.namelist())=={'native.json',*frames},'unexpected proof member')
    for attempt in (1,2):
        try:
            print(f'Drive upload {attempt}/2: {remote}',flush=True)
            C.rc('copyto',str(p),remote,'--immutable')
            print('Drive terugleescontrole...',flush=True)
            need(sha(C.rc('cat',remote))==h,'Drive readback hash mismatch; bron behouden')
            backup='PASS';break
        except ValueError as e:
            backup='INCONCLUSIVE: '+str(e)[:300];break
        except Exception as e:
            detail=getattr(e,'stderr',None)
            if isinstance(detail,bytes):detail=detail.decode(errors='replace')
            backup='INCONCLUSIVE: '+str(detail or e).strip()[-300:]
            print('Drive: '+backup,flush=True)
    print('Bewijs '+str(p)+' · Drive '+backup,flush=True)
    return dict(file=p.name,local_path=str(p),remote=remote,backup=backup,sha256=h)
class Handler(C.Handler):
    def do_GET(self):
        try:
            p=self.path
            if p=='/health':return self.send(dict(revision=REV,git=GIT))
            if p=='/battery' or p.startswith('/vendor/'):return super().do_GET()
            if p in ('/'+k+'.glb' for k in ASSETS):return self.send(ASSET_BYTES[p[1:-4]],'model/gltf-binary')
            name='index.html' if p=='/' else p[1:]
            if name in FILES:
                f,kind=FILES[name];return self.send(f.read_bytes(),kind)
            self.send({'error':'not found'},status=404)
        except Exception as e:self.send({'error':str(e)},status=500)
    def do_POST(self):
        if self.path!='/record':return self.send({'error':'not found'},status=404)
        if not LOCK.acquire(False):return self.send({'error':'busy'},status=409)
        try:
            need(self.headers.get('Origin')=='http://127.0.0.1:'+str(self.server.server_port),'origin')
            need(self.headers.get('Content-Type')=='application/json','content type')
            n=int(self.headers.get('Content-Length','0'));need(0<n<=48*1024*1024,'body size');self.connection.settimeout(30);self.send(record(json.loads(self.rfile.read(n))))
        except Exception as e:self.send({'error':str(e)},status=400)
        finally:LOCK.release()
def main():
    global GIT,ASSET_BYTES
    p=argparse.ArgumentParser();p.add_argument('--git');p.add_argument('--upload-only',metavar='ZIP_NAME');a=p.parse_args()
    if a.upload_only:
        need(pathlib.Path(a.upload_only).name==a.upload_only,'alleen ZIP-bestandsnaam')
        result=upload_proof(DOWNLOAD/a.upload_only);return 0 if result['backup']=='PASS' else 1
    need(a.git and re.fullmatch('[a-f0-9]{40}',a.git),'pinned Git revision');GIT=a.git
    check_download();print('Bewijsmap: '+str(DOWNLOAD),flush=True)
    ASSET_BYTES=C.preflight()
    with http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        url='http://127.0.0.1:'+str(server.server_port)+'/';threading.Thread(target=server.serve_forever,daemon=True).start()
        with urllib.request.urlopen(url+'health',timeout=5) as f:need(json.load(f)['git']==GIT,'health')
        print('Open Chrome: '+url,flush=True)
        if shutil.which('termux-open-url'):subprocess.Popen(['termux-open-url',url])
        try:threading.Event().wait()
        except KeyboardInterrupt:server.shutdown()
if __name__=='__main__':sys.exit(main())
