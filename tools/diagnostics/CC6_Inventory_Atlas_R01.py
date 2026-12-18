#!/usr/bin/env python3
"""CC6 R09G diagnostic only. Python stdlib; no installations/deletions or changes to project assets."""
import argparse, collections, datetime, hashlib, http.server, json, os, pathlib, re, secrets, shutil, struct, subprocess, sys, threading, time, urllib.error, urllib.request, uuid, zipfile, zlib
P=pathlib.Path
REV='R01'; REF='0328dd5ffc11035b284e31e7c0b35976324610d5'
HOME=P.home(); SHARED=P('/storage/emulated/0'); PROJECT=SHARED/'Documents/CC6'; DOWNLOAD=SHARED/'Download'; VENDOR=HOME/'CC6_BABYLON_R03/vendor'
EXPECTED={
 'R08/CC6_R08_WORLD_ac63d6bba417.zip':'ac63d6bba4179215ff3b67a93defaf96c922b358425463049df95cb92daf250b',
 'R08A/CC6_R08A_LAYERS_ccb1e41b3770.zip':'ccb1e41b3770c6555d29900a24914f0b0a5dd8530a2c188f076300784e969d57',
 'R09G/CC6_R09G_FLIGHT_ASSETS_R02.zip':'a0a655073d24683e3fdc229776f78c14fcaabaa56fc354694a80398385f3f973'}
ATLAS_SHA='f576aba50b8f72d9f9e631659534986821bd75a235c4f2b562608bee9e7bdfca'
MEMBERS={'layers.json':'7dff9f079697c1275a57557b237abb425659074a8c6ef0a34e6204d3a6c51871','atlas.png':ATLAS_SHA,'near.bin':'4561ad09098801e2ede31ff78136b4bdd467877a12b8f1a3490d5013ce6b117a'}
VENDORS={"babylon.js":"d252dd1d16e568d1194273179c227341c602e5be3536eb84e118b160d72883a0","babylonjs.loaders.min.js":"54569c5373c3834e8d94c62a25d0390d2d513266101b7b41c07b60944ccba88c","glslang.js":"c3a3c2a47284b16b60293fa08a5842fbe8689ac617edc857ab6cb8134a590db4","glslang.wasm":"d79453e0803ebcdf3753c6b1d8d51543b52fed96f7f0d4aec94acd847e225169","twgsl.js":"b4f1f66263b801210f955f74aa71f1939be647ce0fd80ea5befd12a78499d5ff","twgsl.wasm":"a434c2decdbb38caadf5f486d806384a1543554828c983c77922b2d92579914c"}
CODE_PINS = {'labs/flight_r09g/route.js': '201a5ce8bcfd421f4ce2c2fd3808b7035f7115314574cf944df7154dfe973c17', 'labs/flight_r09g/index.html': 'ba3501f6c9aaa75c5a2a759bdb3bf730d64cae2f372086550121cc823fc150f9', 'labs/flight_r09g/style.css': '7eefccd06aa1f8babc39256066636260b9057ef9ba1b975edf38399db4d53838', 'labs/flight_r09g/app.js': '591865910a5d5ea680061eef9325aca338e30b1e93e6a9001a9aa500bb7ce76b', 'labs/flight_r09g/serve.py': '42e27ae5a9c0d9340b40fbdf9747918a24f0192cf4fae6b4995461ede765da15', 'labs/babylon_geo_r09e/app.js': 'ef7a77825077ded4c3281e73ce8b0cbd61392cc3fe025a89bf6795f9432689e6', 'labs/babylon_geo_r09e/serve.py': 'e2e23ba42915ce5b9ed6b2cbbd6ad10726b06cf28e74fb52554ddb3855ae6589'}
SOURCE_SHA='56b41549e0dc797d3fa7daf4d2960af5cd32dd77660b5c359257debd1beff73e'
CSP="default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; worker-src 'self' blob:; frame-ancestors 'none'"
START=time.monotonic()
def log(s): print(f'[{time.monotonic()-START:7.1f}s] {s}',flush=True)
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def digest(data):return hashlib.sha256(data).hexdigest()
def timed_file(p,expected):
    t=time.monotonic();r={'path':str(p),'expected':expected}
    try:
        if not p.is_file():return {**r,'status':'INCONCLUSIVE','reason':'missing'}
        r.update(bytes=p.stat().st_size,sha256=sha(p),seconds=round(time.monotonic()-t,4))
        r['status']='PASS' if r['sha256']==expected else 'PROJECT_FAIL'
    except Exception as e:r.update(status='INCONCLUSIVE',error=str(e))
    return r
def command(args,timeout=8):
    try:
        r=subprocess.run(args,capture_output=True,text=True,timeout=timeout)
        return {'returncode':r.returncode,'stdout':r.stdout[:5000],'stderr':r.stderr[:1500]}
    except Exception as e:return {'error':str(e)}
def battery():
    if not shutil.which('termux-battery-status'):return {'status':'NOT_RUN','reason':'Termux API missing'}
    r=command(['termux-battery-status'],8)
    try:
        b=json.loads(r['stdout']);return {'status':'PASS','utc':utc(),'battery_temperature_c':b.get('temperature'),'percentage':b.get('percentage'),'status_value':b.get('status'),'plugged':b.get('plugged')}
    except Exception:return {'status':'INCONCLUSIVE','details':r}
def environment():
    r={'utc':utc(),'python':sys.version,'platform':sys.platform,'battery':battery(),'storage':{},'android':{}}
    for path in (HOME,PROJECT,DOWNLOAD):
        try:
            d=shutil.disk_usage(path);r['storage'][str(path)]={'total':d.total,'free':d.free}
        except OSError as e:r['storage'][str(path)]={'error':str(e)}
    try:r['meminfo']={l.split(':')[0]:l.split(':',1)[1].strip() for l in P('/proc/meminfo').read_text().splitlines() if l.startswith(('MemTotal:','MemAvailable:','SwapTotal:','SwapFree:'))}
    except OSError as e:r['meminfo_error']=str(e)
    for k in ('ro.product.model','ro.build.version.release','ro.build.version.sdk','ro.soc.model'):
        if shutil.which('getprop'):r['android'][k]=command(['getprop',k]).get('stdout','').strip()
    if shutil.which('rclone'):r['rclone']=command(['rclone','version']).get('stdout','').splitlines()[:3]
    if shutil.which('git') and (HOME/'CC6/.git').exists():
        r['local_git']={k:command(['git','-C',str(HOME/'CC6'),*args]) for k,args in [('head',['rev-parse','HEAD']),('branch',['branch','--show-current']),('status',['status','--porcelain','--untracked-files=no'])]}
    return r
def discover():
    roots=[PROJECT,HOME/'CC6',HOME/'CC6_BABYLON_R03']
    for pattern in ('CC6_FLIGHT.*','CC6_R09G*','CC6_BABYLON_R0*'):
        roots.extend(sorted(HOME.glob(pattern)))
    try:roots.extend(p for p in sorted(DOWNLOAD.iterdir()) if p.name.upper().startswith('CC6') and not p.name.startswith('CC6_Inventory_Atlas_'))
    except OSError:pass
    return list(dict.fromkeys(roots))
SKIP={'.git','.ssh','.gnupg','.cache','node_modules','__pycache__','.venv','venv','.config'}
def inventory(roots,seconds=75,maxfiles=100000):
    entries=[];errors=[];skipped=[];seen=set();start=time.monotonic();last=start;truncated=False
    def add(p,root):
        nonlocal truncated
        if p.is_symlink():return
        try:
            st=p.stat()
            if not p.is_file():return
            key=str(p.absolute())
            if key in seen:return
            seen.add(key)
            if p.name.lower() in ('.env','credentials.json','rclone.conf') or p.suffix.lower() in ('.pem','.key','.p12'):return
            entries.append({'path':key,'root':str(root),'bytes':st.st_size,'mtime':st.st_mtime,'ext':p.suffix.lower(),'device':st.st_dev,'inode':st.st_ino})
        except OSError as e:
            if len(errors)<1000:errors.append(str(e))
    for root in roots:
        if time.monotonic()-start>seconds or len(entries)>=maxfiles:truncated=True;break
        if root.is_symlink():skipped.append(str(root));continue
        if not root.exists():skipped.append(str(root)+' : missing');continue
        log('Inventarisatie '+str(root))
        if root.is_file():add(root,root);continue
        for directory,dirs,files in os.walk(root,followlinks=False,onerror=lambda e:errors.append(str(e)) if len(errors)<1000 else None):
            blocked=[d for d in dirs if d in SKIP or d.startswith('.') or (P(directory)/d).is_symlink()]
            skipped.extend(str(P(directory)/d) for d in blocked[:20])
            dirs[:]=[d for d in dirs if d not in blocked]
            for name in files:
                if len(entries)>=maxfiles or time.monotonic()-start>seconds:truncated=True;break
                add(P(directory)/name,root)
                if time.monotonic()-last>8:log(f'{len(entries)} bestanden gevonden');last=time.monotonic()
            if truncated:break
        if truncated:break
    byroot=collections.defaultdict(lambda:[0,0]);byext=collections.defaultdict(lambda:[0,0])
    for e in entries:
        for d,k in ((byroot,e['root']),(byext,e['ext'])):d[k][0]+=1;d[k][1]+=e['bytes']
    return entries,{'roots':[str(p) for p in roots],'counts':len(entries),'bytes':sum(x['bytes'] for x in entries),'by_root':dict(byroot),'by_extension':dict(byext),'errors':errors,'skipped_roots_examples':skipped[:300],'skipped_dir_count':len(skipped),'complete_within_scope':not truncated and not errors,'truncated':truncated,'seconds':round(time.monotonic()-start,3),'largest':sorted(entries,key=lambda x:x['bytes'],reverse=True)[:50]}
def duplicates(entries,budget=512*1024**2,seconds=35):
    groups=collections.defaultdict(list);start=time.monotonic();done=0;skips=0;matches=[]
    for e in entries:
        if e['bytes']>=65536:groups[e['bytes']].append(e)
    for size,es in sorted(groups.items(),reverse=True):
        if len(es)<2:continue
        if done+size*len(es)>budget or time.monotonic()-start>seconds:skips+=len(es);continue
        dig=collections.defaultdict(list)
        for e in es:
            try:dig[sha(P(e['path']))].append(e);done+=size
            except OSError:skips+=1
        for h,rows in dig.items():
            physical={(x['device'],x['inode']) if x['inode'] else x['path'] for x in rows}
            if len(rows)>1:matches.append({'sha256':h,'bytes_each':size,'paths':[x['path'] for x in rows],'estimated_duplicate_bytes':size*(len(physical)-1)})
    return {'verified_groups':matches,'candidate_savings_bytes':sum(x['estimated_duplicate_bytes'] for x in matches),'hashed_bytes':done,'unexamined_candidates':skips,'budget_bytes':budget,'seconds':round(time.monotonic()-start,3),'note':'Same SHA256 only; no deletion, dependencies and backups not verified.'}
def png_info(data):
    if data[:8]!=b'\x89PNG\r\n\x1a\n':raise ValueError('PNG signature')
    off=8;chunks=[];end=False;dim=None
    while off<len(data):
        if off+12>len(data):raise ValueError('truncated chunk')
        n=struct.unpack_from('>I',data,off)[0];endoff=off+12+n
        if endoff>len(data):raise ValueError('truncated PNG data')
        k=data[off+4:off+8];payload=data[off+8:off+8+n]
        if (zlib.crc32(k+payload)&0xffffffff)!=struct.unpack_from('>I',data,off+8+n)[0]:raise ValueError('PNG CRC '+str(k))
        if k==b'IHDR':
            if n!=13:raise ValueError('IHDR length')
            dim=struct.unpack('>IIBBBBB',payload)
        chunks.append(k.decode('ascii','replace'));off=endoff
        if k==b'IEND':end=True;break
    if not end or off!=len(data) or not dim or 'IDAT' not in chunks or chunks[0]!='IHDR':raise ValueError('PNG structure')
    w,h,depth,col,comp,flt,interlace=dim
    return {'width':w,'height':h,'bit_depth':depth,'color_type':col,'interlace':interlace,'chunks':dict(collections.Counter(chunks)),'rgba_bytes':w*h*4,'sha256':digest(data),'crc_status':'PASS','expected_dimensions':(w,h)==(2048,768)}
def glb_summary(data):
    if len(data)<20 or data[:4]!=b'glTF':return {'status':'INCONCLUSIVE','reason':'invalid GLB header'}
    version,total,n=struct.unpack_from('<III',data,4)
    if n>len(data)-20 or data[16:20]!=b'JSON':return {'status':'INCONCLUSIVE','reason':'JSON chunk incomplete'}
    j=json.loads(data[20:20+n])
    return {'version':version,'declared_bytes':total,'nodes':len(j.get('nodes',[])),'meshes':len(j.get('meshes',[])),'primitives':sum(len(m.get('primitives',[])) for m in j.get('meshes',[])),'materials':len(j.get('materials',[])),'images':len(j.get('images',[])),'textures':len(j.get('textures',[])),'extensions_used':j.get('extensionsUsed',[]),'animations':len(j.get('animations',[]))}
def inspect_archive(p,expected,kind):
    r=timed_file(p,expected);atlas=None;log(p.name+' '+r['status'])
    if r['status']!='PASS':return r,atlas
    try:
        with zipfile.ZipFile(p) as z:
            r['members']=[]
            manifest={}
            if 'report.json' in z.namelist():
                with z.open('report.json') as f:manifest=json.load(f)
            pins=MEMBERS if kind=='R08A' else {k:v.get('sha256') for k,v in manifest.get('files',{}).items() if isinstance(v,dict)}
            for q in z.infolist():
                if q.is_dir():continue
                t=time.monotonic();h=hashlib.sha256();prefix=b'';size=0;data=None
                with z.open(q) as f:
                    if q.filename=='atlas.png':
                        if q.file_size>16*1024**2:raise ValueError('atlas too large')
                        data=f.read();h.update(data);size=len(data);atlas=data
                    else:
                        while True:
                            chunk=f.read(1024*1024)
                            if not chunk:break
                            h.update(chunk);size+=len(chunk)
                            if q.filename.endswith('.glb') and len(prefix)<4*1024**2:prefix+=chunk[:4*1024**2-len(prefix)]
                info={'name':q.filename,'zip_bytes':q.compress_size,'bytes':size,'sha256':h.hexdigest(),'decompress_read_hash_seconds':round(time.monotonic()-t,4),'crc':'PASS'}
                if q.filename in pins:info['pin_status']='PASS' if pins[q.filename]==h.hexdigest() else 'PROJECT_FAIL'
                if prefix:
                    try:info['glb']=glb_summary(prefix)
                    except (ValueError,TypeError) as e:info['glb']={'status':'INCONCLUSIVE','error':str(e)}
                if data is not None:info['png']=png_info(data)
                r['members'].append(info);log('  '+q.filename+' '+str(round(size/1e6,2))+' MB / '+str(info['decompress_read_hash_seconds'])+' s')
            r['expanded_bytes']=sum(x['bytes'] for x in r['members']);r['member_hash_failures']=[x['name'] for x in r['members'] if x.get('pin_status')=='PROJECT_FAIL']
            if r['member_hash_failures']:r['status']='PROJECT_FAIL'
            r['archive_member_read_seconds']=round(sum(x['decompress_read_hash_seconds'] for x in r['members']),4)
    except Exception as e:r.update(status='PROJECT_FAIL',error=str(e));atlas=None
    return r,atlas
def live_http(port):
    if not 1<=port<=65535:return {'status':'NOT_RUN','reason':'no port'}
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    result={'port':port}
    try:
        with opener.open(f'http://127.0.0.1:{port}/health',timeout=3) as f:
            health=json.loads(f.read(65536))
        result['health']=health
        if health.get('revision')!='R09G':return {**result,'status':'INCONCLUSIVE','reason':'not R09G; no further probe'}
        t=time.monotonic()
        with opener.open(f'http://127.0.0.1:{port}/atlas.png',timeout=8) as f:
            raw=f.read(16*1024**2+1);result.update(http_status=f.status,content_type=f.headers.get('Content-Type'),csp=f.headers.get('Content-Security-Policy'),bytes=len(raw),seconds=round(time.monotonic()-t,4),sha256=digest(raw))
        result['png']=png_info(raw);result['status']='PASS' if digest(raw)==ATLAS_SHA and result['content_type']=='image/png' else 'PROJECT_FAIL'
    except Exception as e:result.update(status='INCONCLUSIVE',error=str(e))
    return result
def previous_evidence():
    out=[]
    try:paths=sorted(DOWNLOAD.glob('CC6_R09G_FLIGHT_*.zip'),key=lambda p:p.stat().st_mtime,reverse=True)[:4]
    except OSError:return out
    for p in paths:
        try:
            with zipfile.ZipFile(p) as z:
                if z.getinfo('report.json').file_size>2*1024**2:continue
                r=json.loads(z.read('report.json'));a=r.get('report',{})
                out.append({'path':str(p),'sha256':sha(p),'git':r.get('git'),'code':r.get('code'),'asset':r.get('bundle'),'status':a.get('status'),'errors':a.get('errors'),'primitive_probe':a.get('primitive_probe'),'assets':a.get('assets'),'battery_before':a.get('battery_before'),'renderer':a.get('renderer')})
        except Exception as e:out.append({'path':str(p),'error':str(e)})
    return out
HTML=b"""<!doctype html><html lang="nl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CC6 atlasdiagnose</title><style>body{background:#121920;color:#e5edf5;font:16px system-ui;margin:16px}canvas{width:256px;height:128px;border:1px solid #536474}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style><h2>CC6 Atlasdiagnose</h2><p>Alleen WebGPU, geen volledige wereldvlucht. Laat dit scherm open.</p><canvas id="surface" width="256" height="128"></canvas><pre id="log">Start...</pre><script src="/vendor/babylon.js"></script><script src="/probe.js"></script></html>"""
JS=r"""'use strict';
const L=document.getElementById('log'),canvas=document.getElementById('surface');
const r={revision:'R01',backend:'webgpu',utc:new Date().toISOString(),userAgent:navigator.userAgent,secureContext:isSecureContext,tests:{},csp:[],errors:[]};
let engine,scene;
function err(e){return String(e?.message||e||'unknown').slice(0,1200)}
function note(s){L.textContent+='\n'+s;fetch('/progress',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({step:s})}).catch(()=>{})}
addEventListener('securitypolicyviolation',e=>r.csp.push({directive:e.violatedDirective,blockedURI:String(e.blockedURI).slice(0,150)}));
addEventListener('error',e=>r.errors.push(err(e.error||e.message)));
addEventListener('unhandledrejection',e=>r.errors.push(err(e.reason)));
function limit(p,ms){let id;return Promise.race([p,new Promise((_,j)=>{id=setTimeout(()=>j(Error('timeout '+ms+' ms')),ms)})]).finally(()=>clearTimeout(id))}
async function check(name,fn){note(name+' bezig');let t=performance.now();try{let v=await fn();r.tests[name]={status:'PASS',ms:Math.round(performance.now()-t),...v};note(name+' PASS');return v}catch(e){r.tests[name]={status:'INCONCLUSIVE',ms:Math.round(performance.now()-t),error:err(e)};note(name+' ONBESLIST: '+err(e));return null}}
async function pixels(tex){
 const B=BABYLON;const mesh=B.MeshBuilder.CreatePlane('probe',{size:2},scene);
 let mat=new B.StandardMaterial('probeMat',scene);mat.disableLighting=true;mat.emissiveTexture=tex;mat.diffuseColor=B.Color3.Black();mat.backFaceCulling=false;mesh.material=mat;
 try{await limit(scene.whenReadyAsync(),10000);engine.beginFrame();scene.render();engine.endFrame();const a=await limit(engine.readPixels(0,0,256,128),5000);let n=0,lo=255,hi=0;for(let i=0;i<a.length;i+=4){const x=(a[i]+a[i+1]+a[i+2])/3;lo=Math.min(lo,x);hi=Math.max(hi,x);if(x>40)n++}return{readback_bytes:a.length,bright_pixels:n,range:[lo,hi],status:a.length>=256*128*4&&hi-lo>10?'PASS':'INCONCLUSIVE'}}
 finally{mesh.dispose();mat.dispose(false,false)}
}
async function texture(url){let tex,active=true;try{
 const load=new Promise((resolve,reject)=>{tex=new BABYLON.Texture(url,scene,false,false,BABYLON.Texture.TRILINEAR_SAMPLINGMODE,()=>{if(active)resolve()},(message,exception)=>reject(Error(String(message||'Texture load failed')+' | '+err(exception))))});
 await limit(load,22000);const s=tex.getSize();if(!tex.isReady()||s.width!==2048||s.height!==768)throw Error('texture size/ready '+JSON.stringify(s));let draw;
 try{draw=await pixels(tex)}catch(e){draw={status:'INCONCLUSIVE',error:err(e)}}
 return{width:s.width,height:s.height,ready:tex.isReady(),draw};
 }finally{active=false;tex?.dispose()}}
async function run(){
 let blob,url;
 try{
  await check('http_atlas',async()=>{let f=await limit(fetch('/atlas.png',{cache:'no-store'}),10000);if(!f.ok)throw Error('HTTP '+f.status);blob=await f.blob();const a=await crypto.subtle.digest('SHA-256',await blob.arrayBuffer());return{http:f.status,mime:blob.type,bytes:blob.size,sha256:Array.from(new Uint8Array(a),v=>v.toString(16).padStart(2,'0')).join('')}});
  if(!blob)throw Error('Geen atlasdata');
  url=URL.createObjectURL(blob);
  await check('browser_decode_blob',async()=>{const image=new Image();image.src=url;await limit(image.decode(),10000);return{width:image.naturalWidth,height:image.naturalHeight}});
  await check('createImageBitmap',async()=>{const b=await limit(createImageBitmap(blob),10000);try{return{width:b.width,height:b.height}}finally{b.close()}});
  const initialized=await check('WebGPU_init',async()=>{
   if(!navigator.gpu||!isSecureContext)throw Error('WebGPU ontbreekt of onveilige context');
   if(!window.BABYLON)throw Error('Babylon ontbreekt');
   const B=BABYLON;if(B.Engine.Version!=='9.40.0')throw Error('Versie '+B.Engine.Version);
   engine=new B.WebGPUEngine(canvas,{antialias:true,preserveDrawingBuffer:true,stencil:true,adaptToDeviceRatio:false});
   await limit(engine.initAsync({jsPath:'/vendor/glslang.js',wasmPath:'/vendor/glslang.wasm'},{jsPath:'/vendor/twgsl.js',wasmPath:'/vendor/twgsl.wasm'}),35000);
   if(!engine.isWebGPU)throw Error('Geen WebGPU');
   engine.setSize(256,128,true);scene=new B.Scene(engine);scene.useRightHandedSystem=true;scene.clearColor=new B.Color4(.04,.06,.10,1);
   const c=new B.FreeCamera('cam',new B.Vector3(0,0,4),scene);c.setTarget(B.Vector3.Zero());scene.activeCamera=c;
   engine.onContextLostObservable?.add(()=>{r.errors.push('GPU context lost');note('GPU context lost')});
   return{babylon:B.Engine.Version,renderer:engine.getGlInfo?.()||null,maxTextureSize:engine.getCaps().maxTextureSize};
  });
  if(initialized){await check('original_blob_Babylon',()=>texture(url));await check('direct_http_Babylon',()=>texture('/atlas.png')); }
 }catch(e){r.errors.push(err(e))}
 finally{if(url)URL.revokeObjectURL(url);try{scene?.dispose();engine?.dispose()}catch(e){r.errors.push(err(e))}r.ended=new Date().toISOString();
  try{const response=await limit(fetch('/result',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(r)}),10000);if(!response.ok)throw Error('HTTP '+response.status);L.textContent+='\nDiagnose ontvangen door Termux. Je kunt terug naar Termux.'}catch(e){L.textContent+='\nRapportfout: '+err(e)}
 }
}run();"""
def browser_probe(atlas,port_wait=180,open_browser=True):
    event=threading.Event();report={};last={'step':'Wachten op Chrome'}
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def send_bytes(self,data,kind,status=200):
            self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('Content-Security-Policy',CSP);self.end_headers();self.wfile.write(data)
        def allowed(self):return self.headers.get('Host')=='127.0.0.1:'+str(self.server.server_port)
        def do_GET(self):
            if not self.allowed():return self.send_bytes(b'','text/plain',403)
            if self.path=='/':return self.send_bytes(HTML,'text/html; charset=utf-8')
            if self.path=='/atlas.png':return self.send_bytes(atlas,'image/png')
            if self.path=='/probe.js':return self.send_bytes(JS.encode(),'application/javascript')
            if self.path.startswith('/vendor/') and self.path[8:] in VENDORS:
                p=VENDOR/self.path[8:];return self.send_bytes(p.read_bytes(),'application/wasm' if p.suffix=='.wasm' else 'application/javascript')
            self.send_bytes(b'','text/plain',404)
        def do_POST(self):
            if not self.allowed() or self.headers.get('Origin')!='http://'+self.headers['Host']:return self.send_bytes(b'','text/plain',403)
            try:
                n=int(self.headers.get('Content-Length','0'));assert 0<n<=250000
                self.connection.settimeout(8);d=json.loads(self.rfile.read(n))
                if self.path=='/progress':
                    last['step']=str(d['step'])[:200];log('Chrome: '+last['step'])
                elif self.path=='/result':
                    if d.get('revision')!='R01' or d.get('backend')!='webgpu':raise ValueError('schema/backend')
                    report.update(d);event.set()
                else:return self.send_bytes(b'','text/plain',404)
                self.send_bytes(b'{"ok":true}','application/json')
            except Exception:return self.send_bytes(b'','text/plain',400)
    with http.server.ThreadingHTTPServer(('127.0.0.1',0),H) as server:
        server.daemon_threads=True;threading.Thread(target=server.serve_forever,daemon=True).start()
        url='http://127.0.0.1:'+str(server.server_port)+'/'
        log('Native atlasproef: '+url)
        if open_browser:
            opened=False
            if shutil.which('am'):
                res=command(['am','start','-a','android.intent.action.VIEW','-d',url,'-p','com.android.chrome'],10)
                opened=res.get('returncode')==0 and 'Error' not in res.get('stdout','')+res.get('stderr','')
            if not opened and shutil.which('termux-open-url'):command(['termux-open-url',url],10)
        t=time.monotonic()
        try:
            while not event.wait(min(8,max(0,port_wait-(time.monotonic()-t)))):
                elapsed=time.monotonic()-t
                log(f'Wacht {int(elapsed)} s · {last["step"]}')
                if elapsed>=port_wait:break
        except KeyboardInterrupt:log('Browserproef afgebroken; inventaris blijft behouden')
        finally:server.shutdown()
    return {'status':'PASS' if event.is_set() else 'INCONCLUSIVE','scope':'Browser report receipt only, not GPU or image acceptance','report':report,'last_step':last['step']}
def upload(path):
    if not shutil.which('rclone'):return {'status':'INCONCLUSIVE','reason':'rclone ontbreekt'}
    remote='drive:CC6/evidence/'+path.name;expected=sha(path)
    for i in range(2):
        log('Drive upload en onafhankelijke SHA256 readback · poging '+str(i+1))
        try:
            r=subprocess.run(['rclone','copyto',str(path),remote,'--immutable','--contimeout','15s','--timeout','45s','--retries','1','--stats','5s','--stats-one-line'],timeout=150)
            if r.returncode:raise RuntimeError('copyto '+str(r.returncode))
            b=subprocess.run(['rclone','cat',remote,'--contimeout','15s','--timeout','45s','--retries','1'],capture_output=True,timeout=120,check=True)
            if digest(b.stdout)!=expected:raise ValueError('Drive SHA256 differs')
            return {'status':'PASS','remote':remote,'sha256':expected}
        except Exception as e:log('Upload onbeslist: '+str(e))
    return {'status':'INCONCLUSIVE','remote':remote,'sha256':expected,'reason':'transfer/readback failed; local ZIP retained'}
def classify(report):
    archive=report.get('archives',{}).get('R08A',{})
    live=report.get('live_http',{})
    tests=report.get('native',{}).get('report',{}).get('tests',{})
    ok=lambda k:tests.get(k,{}).get('status')=='PASS'
    if archive.get('status')=='PROJECT_FAIL':return 'Lokale winterlaag wijkt af; herstel pas na analyse'
    if live.get('status')=='PROJECT_FAIL':return 'Actuele server levert afwijkende atlas of MIME'
    if ok('direct_http_Babylon') and not ok('original_blob_Babylon') and 'original_blob_Babylon' in tests:return 'Sterke aanwijzing: Blob-URL laadpad; directe HTTP laadroute werkt in minimale proef'
    if ok('original_blob_Babylon') and ok('direct_http_Babylon'):return 'Beide laadpaden werken geïsoleerd; volle wereld, geheugen/lifecycle of timing nader onderzoeken'
    if ok('browser_decode_blob') and ok('WebGPU_init') and 'direct_http_Babylon' in tests:return 'Browserdecode werkt; onderzoek Babylon/WebGPU textureupload en daadwerkelijke callbackfout'
    return 'Onbeslist: lees gemeten stappen en foutdetails'
def write_zip(report,entries,outdir):
    outdir.mkdir(parents=True,exist_ok=True)
    name='CC6_Inventory_Atlas_R01_'+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_'+uuid.uuid4().hex[:8]+'.zip';p=outdir/name
    with zipfile.ZipFile(p,'x',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        z.writestr('report.json',json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False))
        z.writestr('inventory.jsonl',''.join(json.dumps(e,ensure_ascii=False)+'\n' for e in entries))
    with zipfile.ZipFile(p) as z:
        if z.testzip() is not None:raise ValueError('ZIP CRC')
    return p
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--port',type=int,default=35461);parser.add_argument('--no-browser',action='store_true');parser.add_argument('--no-upload',action='store_true');parser.add_argument('--upload-only',type=P);a=parser.parse_args()
    log('CC6 inventarisatie en atlasdiagnose R01 · alleen leestoegang')
    if a.upload_only:
        p=a.upload_only.resolve();assert p.parent==DOWNLOAD.resolve() and re.fullmatch(r'CC6_Inventory_Atlas_R01_\d{8}T\d{6}Z_[0-9a-f]{8}\.zip',p.name)
        with zipfile.ZipFile(p) as z:assert z.testzip() is None and set(z.namelist())=={'report.json','inventory.jsonl'}
        u=upload(p);log(str(u));return 0 if u['status']=='PASS' else 2
    report={'revision':REV,'pinned_runtime_commit':REF,'script_sha256':sha(P(__file__)),'scope':'Non-destructive inventory and isolated WebGPU atlas test; no performance or visual approval','start_utc':utc(),'environment':environment()}
    entries=[];atlas=None
    try:
        report['live_http']=live_http(a.port)
        report['previous_flight_evidence']=previous_evidence()
        report['roots']=discover();roots=report.pop('roots');entries,report['inventory']=inventory(roots)
        log(f'{len(entries)} bestanden; {report["inventory"]["bytes"]/1e9:.3f} GB binnen scope')
        report['duplicates']=duplicates(entries)
        report['archives']={}
        for rel,h in EXPECTED.items():
            p=PROJECT/'derived/geodata'/rel;kind=rel.split('/')[0]
            rr,data=inspect_archive(p,h,kind);report['archives'][kind]=rr
            if kind=='R08A' and rr['status']=='PASS':atlas=data
        report['vendor']={n:timed_file(VENDOR/n,h) for n,h in VENDORS.items()}
        installs=[p for p in roots if p.is_dir() and (p/'labs/flight_r09g').is_dir()]
        report['installs']=[{'root':str(p),'source_zip':timed_file(p/'source.zip',SOURCE_SHA),'code':{n:timed_file(p/n,h) for n,h in CODE_PINS.items()}} for p in installs]
        if not a.no_browser and atlas and digest(atlas)==ATLAS_SHA and all(x['status']=='PASS' for x in report['vendor'].values()):
            report['native']=browser_probe(atlas)
        else:report['native']={'status':'NOT_RUN','reason':'skip requested or pinned atlas/vendor unavailable'}
    except KeyboardInterrupt:report['interrupted']=True;log('Onderbroken; verzamel reeds aanwezige resultaten')
    except Exception as e:report['exception']=str(e);log('Diagnosefout: '+str(e))
    report['diagnostic_conclusion']=classify(report);report['battery_after']=battery();report['end_utc']=utc();report['elapsed_seconds']=round(time.monotonic()-START,3)
    p=write_zip(report,entries,DOWNLOAD);log('Bewijs lokaal: '+str(p));log('SHA256 '+sha(p));log(report['diagnostic_conclusion'])
    if a.no_upload:log('Drive upload NOT_RUN');return 2
    u=upload(p);log('Drive '+u['status']+' · '+u.get('remote',''));log('Lokale bewijs ZIP behouden')
    # Exit success indicates transfer only, never full flight acceptance.
    return 0 if u['status']=='PASS' and 'exception' not in report and not report.get('interrupted') else 2
if __name__=='__main__':sys.exit(main())
