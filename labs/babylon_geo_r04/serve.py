#!/usr/bin/env python3
"""Local-only R03 Babylon compatibility candidate; explicit dependency preflight."""
import base64, datetime, gzip, hashlib, http.server, json, math, os, errno, re, pathlib, shutil, subprocess, sys, tempfile, urllib.request, urllib.parse, uuid, zipfile
ROOT=pathlib.Path(__file__).resolve().parent
ASSET_ROOT=pathlib.Path.home()/'CC6_BABYLON_R03'
REVISION='R04'
EVIDENCE=pathlib.Path('/storage/emulated/0/Documents/CC6/evidence')
PORT=8792; VERSION='9.40.0'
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
    need(isinstance(name,str) and re.fullmatch(r'CC6_BABYLON_R04_FEEDBACK_(webgpu|webgl2)_\d{8}T\d{6}Z_[0-9a-f]{8}\.json\.gz',name),'Invalid receipt')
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
    raise ValueError('No free port in 8792..8799; no existing server stopped')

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

# R04 regional source preparation. Embedded into the allowlisted server for browser delivery.
# Uses native GDAL CLI, no extra Python packages. No rendering, height interpolation or source deletion.
import array, fcntl, threading, time
REG_ROOT=pathlib.Path('/storage/emulated/0/Documents/CC6')
REG_REL=pathlib.Path('derived/geodata/R04_BASE')
REG_BBOX=(113000,481000,120000,488000)
REG_ORIGIN=(116736.927,484336.787)
REG_SOURCE_REPORT='fb1d3a04aab4b399664ba875f00917e375e5e6bf2f76764525e57aa52a0c7575'
REG_AHN='https://api.ellipsis-drive.com/v3/ogc/wcs/51e11c02-1065-463d-a0b0-263d80293b16'
REG_COVERAGE='41eaf86f-fa84-48f7-a949-355044ed0e4e'
REG_SOURCE_INDEX={'113000_481000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_113000_481000_RGB_JPEG_hrl.tif', 'bytes': 82487330, 'sha256': '9cd5505afcf6e8bc908d368cbc4daed21fd819dadc2ce00e5d2840471ee9d68a'}, '113000_482000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_113000_482000_RGB_JPEG_hrl.tif', 'bytes': 94398878, 'sha256': '64cffd86272a54204c4679473965940b819b3361cdbe0b8e61ce0fdd266e6df3'}, '113000_483000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_113000_483000_RGB_JPEG_hrl.tif', 'bytes': 94046882, 'sha256': 'd0176cd4e69a48af8f21fbfb8a03a2e3629f80144defc8022ed5168de7f64b0d'}, '113000_484000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_113000_484000_RGB_JPEG_hrl.tif', 'bytes': 93813387, 'sha256': '080285aaefe1fc70be056258aa16de890c370c1103658e4d65fffb41ce0af928'}, '113000_485000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_113000_485000_RGB_JPEG_hrl.tif', 'bytes': 94547202, 'sha256': '6cdf08346d705a0fd67cf479357b02da10ed411ff9f9a7d308cdd3cf8c42d592'}, '113000_486000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_113000_486000_RGB_JPEG_hrl.tif', 'bytes': 98004223, 'sha256': '9b1a4aa9f31a6305ef3ec5aeeb8051812d429767377419757547fb91e21f9f26'}, '113000_487000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_113000_487000_RGB_JPEG_hrl.tif', 'bytes': 93219167, 'sha256': '51c15dbaf20dd4b8e9e5a08bda4551eca23b9860b6ee9ad042a0bf446436d1d1'}, '114000_481000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_114000_481000_RGB_JPEG_hrl.tif', 'bytes': 85030136, 'sha256': 'dcee8e8ce3b79ecef127f44fbeeb50168d09416e4c71f360a3fe736524b77cb7'}, '114000_482000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_114000_482000_RGB_JPEG_hrl.tif', 'bytes': 96033177, 'sha256': 'f7a816724bc8b84a9b9179d46c5683dc01174c80e1a14ae9df8c954e75993251'}, '114000_483000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_114000_483000_RGB_JPEG_hrl.tif', 'bytes': 94559902, 'sha256': 'e4f342f12c212a00dd5d5c59947745bd443e888bffd3d8286e9f85a747d2ac89'}, '114000_484000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_114000_484000_RGB_JPEG_hrl.tif', 'bytes': 91871727, 'sha256': '4a3b254381537c216e97ee853c5a0f6c60e868e2c46bf2a5a2f1f1d75ce05eb5'}, '114000_485000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_114000_485000_RGB_JPEG_hrl.tif', 'bytes': 89479025, 'sha256': 'c899af846e71b911987ef2a9d5d386291a6bf2faec2ae405f9db1a1ab308de31'}, '114000_486000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_114000_486000_RGB_JPEG_hrl.tif', 'bytes': 89507659, 'sha256': '7a72de00612784e01a5babcdcb83f4be42f62ec5aa3d007a4f4c32e9814e20a7'}, '114000_487000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_114000_487000_RGB_JPEG_hrl.tif', 'bytes': 88458813, 'sha256': '6fcbeac90af01659cf03f43949b91189f428d59bcf35003d20271f401111d51b'}, '115000_481000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_115000_481000_RGB_JPEG_hrl.tif', 'bytes': 91007708, 'sha256': '8d2d7c4fdcce7f2c3cae2086d40f5c2cc016e7c933b26e475519f4e8a341cbad'}, '115000_482000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_115000_482000_RGB_JPEG_hrl.tif', 'bytes': 87431604, 'sha256': 'da7c093157d47be6b7928401e6461f78787b37021d0b54723812abfae244b27c'}, '115000_483000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_115000_483000_RGB_JPEG_hrl.tif', 'bytes': 92961971, 'sha256': 'fa3a1a487228a7d566d779f7f413672c29ebede2f0ecac9df44490571483698f'}, '115000_484000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_115000_484000_RGB_JPEG_hrl.tif', 'bytes': 92996226, 'sha256': 'c6f30cebe2eefc18edef6fcbf6bd058434fa2c79cd1c385202b589b04a892185'}, '115000_485000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_115000_485000_RGB_JPEG_hrl.tif', 'bytes': 85161211, 'sha256': '76cbe6bfaa4d8787fcfafead8a9c0494388cd9bd6b91920f6d80b9d522c04adf'}, '115000_486000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_115000_486000_RGB_JPEG_hrl.tif', 'bytes': 86978409, 'sha256': 'cd4882beff492ff7e7ecdb80a9893fc1d43bf7a467dcbfa185a24a9f91efce89'}, '115000_487000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_115000_487000_RGB_JPEG_hrl.tif', 'bytes': 90742542, 'sha256': 'f9ef91e593456e4d782eed3a644265eb7f290216a1b88c7bc647294290700310'}, '116000_481000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_116000_481000_RGB_JPEG_hrl.tif', 'bytes': 93242857, 'sha256': '29e26740e37e07610bd4e6efa357f2621d12103719d577f5b36278c110a1fc69'}, '116000_482000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_116000_482000_RGB_JPEG_hrl.tif', 'bytes': 68943536, 'sha256': '5679c1ea082f23aaaa74fcf75533b9604a4181182cf5ebd785f3cfc32b0c4bef'}, '116000_483000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_116000_483000_RGB_JPEG_hrl.tif', 'bytes': 87626844, 'sha256': '9815da724948fc63be79093ba108a3d67ad35bf9a1441856f8ba31462b2a3413'}, '116000_484000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_116000_484000_RGB_JPEG_hrl.tif', 'bytes': 90025328, 'sha256': 'c00d736a8aadde09c3dc7a839dd6fd787836910c883bb2fefab0664bc841c47d'}, '116000_485000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_116000_485000_RGB_JPEG_hrl.tif', 'bytes': 90884380, 'sha256': '4252f087be2cdc788c956ffcdebf665c84f3fab56c9ed0000ba351020ef6d186'}, '116000_486000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_116000_486000_RGB_JPEG_hrl.tif', 'bytes': 74320139, 'sha256': 'da5a68c61581fea0b524d9e2b0f6254be5ae18fd98dd8170f03f7f9c69f64123'}, '116000_487000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_116000_487000_RGB_JPEG_hrl.tif', 'bytes': 87023904, 'sha256': 'f10c12e66effbd32040c12e8a3973057aed1fdba713ca6558f31b979bc5dbace'}, '117000_481000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_117000_481000_RGB_JPEG_hrl.tif', 'bytes': 98201075, 'sha256': '0803176fab4a35e087346c5f1092557310035a066454d6fa4f7628b65b97e6fb'}, '117000_482000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_117000_482000_RGB_JPEG_hrl.tif', 'bytes': 74651105, 'sha256': 'a0cea953d931ba6f5bfd1b37451df5235eeb8db8ae2510a6720de7ada8a5905e'}, '117000_483000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_117000_483000_RGB_JPEG_hrl.tif', 'bytes': 92937770, 'sha256': 'aa358cf6bdbfe2b0af8aa2cb283c1a6b608dcfbc5755ab90d834ed5919e3196d'}, '117000_484000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_117000_484000_RGB_JPEG_hrl.tif', 'bytes': 87311114, 'sha256': '370b80634b7838c97c3c7c43171be1c16ea13ffd907874eb600ff4e0cb7dc77b'}, '117000_485000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_117000_485000_RGB_JPEG_hrl.tif', 'bytes': 87363565, 'sha256': '7c3dff758c5debc6bf1525dc4af3a82c406017d7c22e3f6f09f30ed0da04493e'}, '117000_486000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_117000_486000_RGB_JPEG_hrl.tif', 'bytes': 91855542, 'sha256': '1cc39efafab6db5553367c94bc480d91a5c85b8bd66388b43d34e24b4c839622'}, '117000_487000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_117000_487000_RGB_JPEG_hrl.tif', 'bytes': 89950874, 'sha256': 'e3d79e0620b81715392da40cbde2623c2b7aefcfcd1606799414794dffb24269'}, '118000_481000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_118000_481000_RGB_JPEG_hrl.tif', 'bytes': 92589471, 'sha256': '6ee2f4bec3468e595f4fed3f970603c474c71298b0f9b6937d96ceca42cc4184'}, '118000_482000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_118000_482000_RGB_JPEG_hrl.tif', 'bytes': 89767878, 'sha256': 'f510f755828730ab742a943ef46db41e836713d99c3bdd4bd01dc3511d083f0c'}, '118000_483000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_118000_483000_RGB_JPEG_hrl.tif', 'bytes': 84780624, 'sha256': '7fafde62d6a3b9dff9575de9fd11db519bfdf6cad55d15498b41cfe24f01ffc3'}, '118000_484000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_118000_484000_RGB_JPEG_hrl.tif', 'bytes': 84306083, 'sha256': '919abce5d6612a73a9c42d6d7b09d9fd2d52c536d631d032c8f8b559d35d32d6'}, '118000_485000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_118000_485000_RGB_JPEG_hrl.tif', 'bytes': 89074745, 'sha256': '59eb7a1317e0dbd4db1c6d2c7fe94dcaedc83cb9da5d7efc8f3a7e2bf7398c9b'}, '118000_486000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_118000_486000_RGB_JPEG_hrl.tif', 'bytes': 91564985, 'sha256': 'cf5aacaca0f4f8fefc92b88c65f19e8fea2beeedab90af34d7869bbac420b105'}, '118000_487000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_118000_487000_RGB_JPEG_hrl.tif', 'bytes': 89693640, 'sha256': '17726a6ba5042311cf3a020b5345b97a030e5d26affe661ccf973f9607981522'}, '119000_481000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_119000_481000_RGB_JPEG_hrl.tif', 'bytes': 92912038, 'sha256': 'e565841cec1420c997f60b039405f34d6392d8fb1d2e483c6d8b32bed9923c97'}, '119000_482000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_119000_482000_RGB_JPEG_hrl.tif', 'bytes': 91592349, 'sha256': '11bc656bc632e64300f61873c4f529e9aa5f7f17b747360c3a05e63e7512f19c'}, '119000_483000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_119000_483000_RGB_JPEG_hrl.tif', 'bytes': 83653109, 'sha256': 'a5c5583df521529c9d894b9bebea989798f59dba14cb5ce1e09fc44167a0f579'}, '119000_484000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_119000_484000_RGB_JPEG_hrl.tif', 'bytes': 89428374, 'sha256': 'a5236cc7755836c35809115c638b90324f861e0e0e452989d3bf608e1824c97a'}, '119000_485000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_119000_485000_RGB_JPEG_hrl.tif', 'bytes': 93753763, 'sha256': 'a5702d6478cef6dfdb4308510f98189dbdaa85615bdc6a7a7f2523773a095262'}, '119000_486000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_119000_486000_RGB_JPEG_hrl.tif', 'bytes': 91328220, 'sha256': 'da4762a1bafeabfa5ae91a979ef7b20441d8bf416363ff808909c7c5de8980de'}, '119000_487000': {'path': 'geodata/PDOK_2026_ORIGINEEL/RGB/2026_119000_487000_RGB_JPEG_hrl.tif', 'bytes': 89212165, 'sha256': '3a449724829d6afb7a29d9aac0c6be311f307ecdb0429ff0171300b8bad8cb7d'}}
REG_LOCK=threading.Lock()
REG_JOB={'state':'idle','step':'Gereed','detail':'RGB 1 m + AHN5 DTM 0,5 m; 49 tegels','done':0,'total':98,'backup':'NOT_RUN','started':None}
REG_CAP=64*1024*1024

def reg_set(**kw):
    with REG_LOCK:REG_JOB.update(kw)
    print('R04',kw.get('step',''),kw.get('detail',''),flush=True)

def reg_snapshot():
    with REG_LOCK:return dict(REG_JOB)

def reg_hash(p,kind='sha256'):
    h=hashlib.new(kind)
    with p.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()

def reg_command(args,timeout=300):
    p=subprocess.run(args,capture_output=True,text=True,timeout=timeout,env={**os.environ,'GDAL_PAM_ENABLED':'NO','GDAL_CACHEMAX':'128','GDAL_NUM_THREADS':'1','LC_ALL':'C'})
    need(p.returncode==0 and not re.search(r'(?im)^\s*(ERROR|FAILURE)\b',p.stderr),args[0]+' mislukt: '+p.stderr[-1200:])
    return p.stdout

def reg_grid():
    tiles=[(x,y) for x in range(REG_BBOX[0],REG_BBOX[2],1000) for y in range(REG_BBOX[1],REG_BBOX[3],1000)]
    return sorted(tiles,key=lambda q:((q[0]+500-REG_ORIGIN[0])**2+(q[1]+500-REG_ORIGIN[1])**2,q))

def reg_key(x,y):return str(x)+'_'+str(y)

def reg_meta(p,x,y,step,n,kind,full=False):
    j=json.loads(reg_command(['gdalinfo','-json']+(['-checksum','-stats'] if full else [])+[str(p)]))
    need(j.get('driverShortName')=='GTiff' and j.get('size')==[n,n],'Rastermaat/formaat wijkt af')
    gt=j.get('geoTransform',[]);need(len(gt)==6 and all(abs(a-b)<1e-7 for a,b in zip(gt,[x,step,0,y+1000,0,-step])),'RD-grid wijkt af')
    wkt=j.get('coordinateSystem',{}).get('wkt','');need(re.search(r'(?:ID|AUTHORITY)\s*\[\s*"EPSG"\s*,\s*"?28992"?\s*\]',wkt),'RD CRS niet aangetoond')
    bands=j.get('bands',[]);count,typ=(3,'Byte') if kind=='RGB' else (2,'Float32')
    need(len(bands)==count and all(b.get('type')==typ for b in bands),'Onverwachte rasterbanden')
    if full:need(all(type(b.get('checksum')) is int and 0<=b['checksum']<=65535 for b in bands),'Checksum decode mislukt')
    if kind=='RGB' and full:
        for b in bands:
            v=b.get('metadata',{}).get('',{}).get('STATISTICS_VALID_PERCENT');need(v is None or float(v)==100,'RGB bevat ongeldige pixels')
    return {'size':[n,n],'geotransform':gt,'epsg':28992,'bands':[{'type':b['type'],'checksum':b.get('checksum'),'nodata':str(b.get('noDataValue'))} for b in bands]}

def reg_validate_mask(raw,header,n):
    h=header.read_text();need(re.search(r'(?im)^\s*interleave\s*=\s*bsq\s*
    def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT),**kw)
    def end_headers(self):
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; worker-src 'self' blob:; object-src 'none'")
        self.send_header('Cache-Control','no-store');super().end_headers()
    def translate_path(self,path):
        if path=='/RADION_terrain_preview.glb':return str(TERRAIN)
        if path in ('/buildings.glb','/water.glb') or path.startswith('/vendor/'):return str(ASSET_ROOT/path.lstrip('/'))
        return super().translate_path(path)
    def do_GET(self):
        if self.path=='/region/status':
            if self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}':self.reply(403,{'error':'Host geweigerd'});return
            self.reply(200,reg_snapshot());return
        if self.path=='/health':
            self.reply(200,{'revision':REVISION,'code_sha256':code_hashes(),'port':self.server.server_port});return
        allowed={'/','/index.html','/style.css','/app.js','/RADION_terrain_preview.glb','/buildings.glb','/water.glb'}|{'/vendor/'+k for k in VENDOR}
        if self.path not in allowed:self.send_error(404);return
        if self.path=='/':self.path='/index.html'
        super().do_GET()
    def reply(self,status,data):
        raw=json.dumps(data).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_POST(self):
        if self.path=='/region/start':
            try:
                origin=f'http://127.0.0.1:{self.server.server_port}'
                need(self.headers.get('Host')==origin[7:] and self.headers.get('Origin')==origin,'Herkomst geweigerd')
                need(self.headers.get('Content-Type')=='application/json' and self.headers.get('Content-Length')=='2' and self.rfile.read(2)==b'{}','Geen parameters toegestaan')
                reg_start();self.reply(202,{'accepted':True})
            except Exception as e:self.reply(400,{'error':str(e)})
            return
        try:
            need(self.path in ('/evidence','/retry') and self.headers.get('Origin') in (f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}'),'Invalid origin');n=int(self.headers.get('Content-Length','0'));need(0<n<=20_000_000,'Invalid body length');data=json.loads(self.rfile.read(n));
            if self.path=='/retry':
                self.reply(200,{'file':data['file'],'backup':retry_feedback(data['file'])});return
            r=data['report'];need(r['schema']==1 and r['stage']=='CC6 Babylon native R03' and r['backend'] in ('webgpu','webgl2'),'Invalid report');validate_feedback(r.get('feedback'));need(r.get('feedback') is None or (r.get('status')=='PASS' and data.get('screenshot')),'Feedback requires visible successful scene and screenshot');EVIDENCE.mkdir(exist_ok=True);need(shutil.disk_usage(EVIDENCE).free>=30_100_000_000,'Insufficient reserve')
            stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8];p=EVIDENCE/('CC6_BABYLON_R04_'+('FEEDBACK_' if r.get('feedback') is not None else '')+r['backend']+'_'+stamp+'.json.gz');r['asset_sha256']={**FILES,'terrain':sha(TERRAIN)};r['vendor']=LOCK;r['code_sha256']=code_hashes();r['ui_revision']=REVISION;files=[]
            if data.get('screenshot'):
                s=data['screenshot'];need(s.startswith('data:image/png;base64,'),'Bad screenshot');raw=base64.b64decode(s.split(',',1)[1],validate=True);need(raw.startswith(b'\x89PNG\r\n\x1a\n'),'Bad PNG');png=p.with_name(p.name[:-8]+'.png');png.write_bytes(raw);r['screenshot_sha256']=sha(png);files.append(png)
            with gzip.open(p,'xt',encoding='utf-8') as f:json.dump(r,f,ensure_ascii=False,allow_nan=False)
            files.append(p);backup=backup_files(files)
            self.reply(200,{'file':p.name,'backup':backup})
        except Exception as e:self.reply(400,{'error':str(e)})

if __name__=='__main__':
    try:
        preflight();server,port=open_server()
        url=f'http://127.0.0.1:{port}/';print('CC6 Babylon R04: '+url,flush=True)
        if shutil.which('termux-open-url'):subprocess.Popen(['termux-open-url',url])
        if server is not None:server.serve_forever()
    except Exception as e:
        print('HOLD:',e,file=sys.stderr,flush=True)
        try:
            EVIDENCE.mkdir(exist_ok=True);p=EVIDENCE/('CC6_BABYLON_R04_PREFLIGHT_'+uuid.uuid4().hex[:8]+'.json.gz')
            with gzip.open(p,'xt',encoding='utf-8') as f:json.dump({'stage':'R03 local dependency/server preflight','status':'INCONCLUSIVE','version':VERSION,'error':str(e),'vendor':LOCK,'script_sha256':sha(__file__)},f)
            rc('copyto',str(p),'drive:CC6/evidence/'+p.name,'--immutable');print('Preflight evidence:',p,flush=True)
        except Exception as e2:print('Evidence backup failed:',e2,file=sys.stderr,flush=True)
        sys.exit(1)
,h),'ENVI interleave wijkt af')
    for key,expected in [('samples',n),('lines',n),('bands',2),('data type',4),('header offset',0)]:
        m=re.search(r'(?im)^\s*'+key+r'\s*=\s*(\d+)\s*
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
            stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8];p=EVIDENCE/('CC6_BABYLON_R04_'+('FEEDBACK_' if r.get('feedback') is not None else '')+r['backend']+'_'+stamp+'.json.gz');r['asset_sha256']={**FILES,'terrain':sha(TERRAIN)};r['vendor']=LOCK;r['code_sha256']=code_hashes();r['ui_revision']=REVISION;files=[]
            if data.get('screenshot'):
                s=data['screenshot'];need(s.startswith('data:image/png;base64,'),'Bad screenshot');raw=base64.b64decode(s.split(',',1)[1],validate=True);need(raw.startswith(b'\x89PNG\r\n\x1a\n'),'Bad PNG');png=p.with_name(p.name[:-8]+'.png');png.write_bytes(raw);r['screenshot_sha256']=sha(png);files.append(png)
            with gzip.open(p,'xt',encoding='utf-8') as f:json.dump(r,f,ensure_ascii=False,allow_nan=False)
            files.append(p);backup=backup_files(files)
            self.reply(200,{'file':p.name,'backup':backup})
        except Exception as e:self.reply(400,{'error':str(e)})

if __name__=='__main__':
    try:
        preflight();server,port=open_server()
        url=f'http://127.0.0.1:{port}/';print('CC6 Babylon R04: '+url,flush=True)
        if shutil.which('termux-open-url'):subprocess.Popen(['termux-open-url',url])
        if server is not None:server.serve_forever()
    except Exception as e:
        print('HOLD:',e,file=sys.stderr,flush=True)
        try:
            EVIDENCE.mkdir(exist_ok=True);p=EVIDENCE/('CC6_BABYLON_R04_PREFLIGHT_'+uuid.uuid4().hex[:8]+'.json.gz')
            with gzip.open(p,'xt',encoding='utf-8') as f:json.dump({'stage':'R03 local dependency/server preflight','status':'INCONCLUSIVE','version':VERSION,'error':str(e),'vendor':LOCK,'script_sha256':sha(__file__)},f)
            rc('copyto',str(p),'drive:CC6/evidence/'+p.name,'--immutable');print('Preflight evidence:',p,flush=True)
        except Exception as e2:print('Evidence backup failed:',e2,file=sys.stderr,flush=True)
        sys.exit(1)
,h);need(m and int(m[1])==expected,'ENVI '+key+' wijkt af')
    m=re.search(r'(?im)^\s*byte order\s*=\s*([01])\s*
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
            stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8];p=EVIDENCE/('CC6_BABYLON_R04_'+('FEEDBACK_' if r.get('feedback') is not None else '')+r['backend']+'_'+stamp+'.json.gz');r['asset_sha256']={**FILES,'terrain':sha(TERRAIN)};r['vendor']=LOCK;r['code_sha256']=code_hashes();r['ui_revision']=REVISION;files=[]
            if data.get('screenshot'):
                s=data['screenshot'];need(s.startswith('data:image/png;base64,'),'Bad screenshot');raw=base64.b64decode(s.split(',',1)[1],validate=True);need(raw.startswith(b'\x89PNG\r\n\x1a\n'),'Bad PNG');png=p.with_name(p.name[:-8]+'.png');png.write_bytes(raw);r['screenshot_sha256']=sha(png);files.append(png)
            with gzip.open(p,'xt',encoding='utf-8') as f:json.dump(r,f,ensure_ascii=False,allow_nan=False)
            files.append(p);backup=backup_files(files)
            self.reply(200,{'file':p.name,'backup':backup})
        except Exception as e:self.reply(400,{'error':str(e)})

if __name__=='__main__':
    try:
        preflight();server,port=open_server()
        url=f'http://127.0.0.1:{port}/';print('CC6 Babylon R04: '+url,flush=True)
        if shutil.which('termux-open-url'):subprocess.Popen(['termux-open-url',url])
        if server is not None:server.serve_forever()
    except Exception as e:
        print('HOLD:',e,file=sys.stderr,flush=True)
        try:
            EVIDENCE.mkdir(exist_ok=True);p=EVIDENCE/('CC6_BABYLON_R04_PREFLIGHT_'+uuid.uuid4().hex[:8]+'.json.gz')
            with gzip.open(p,'xt',encoding='utf-8') as f:json.dump({'stage':'R03 local dependency/server preflight','status':'INCONCLUSIVE','version':VERSION,'error':str(e),'vendor':LOCK,'script_sha256':sha(__file__)},f)
            rc('copyto',str(p),'drive:CC6/evidence/'+p.name,'--immutable');print('Preflight evidence:',p,flush=True)
        except Exception as e2:print('Evidence backup failed:',e2,file=sys.stderr,flush=True)
        sys.exit(1)
,h);need(m,'ENVI byte order ontbreekt');swap=(m[1]=='0')!=(sys.byteorder=='little')
    cells=n*n;need(raw.stat().st_size==cells*8,'ENVI omvang wijkt af');valid=0;lo=float('inf');hi=-lo
    with raw.open('rb') as a,raw.open('rb') as b:
        b.seek(cells*4)
        for start in range(0,cells,262144):
            count=min(262144,cells-start);z=array.array('f');mask=array.array('f');z.fromfile(a,count);mask.fromfile(b,count)
            if swap:z.byteswap();mask.byteswap()
            for v,mv in zip(z,mask):
                if math.isfinite(v):
                    need(mv==1.0 and -100<=v<=1000,'Ongeldige DTM hoogte/masker');valid+=1;lo=min(lo,v);hi=max(hi,v)
                else:need(math.isnan(v) and math.isnan(mv),'Ongeldige DTM NoData/masker')
    need(valid>0,'DTM volledig leeg');return {'valid':valid,'missing':cells-valid,'min_m':lo,'max_m':hi,'mask':'observed band2 1 on finite, NaN on missing','vertical_crs':'INCONCLUSIVE: NAP per AHN documentation, not independently established for returned file'}

def reg_dtm(x,y,p):
    q=REG_AHN+'?'+urllib.parse.urlencode({'service':'WCS','version':'1.0.0','request':'GetCoverage','coverage':REG_COVERAGE,'crs':'EPSG:28992','response_crs':'EPSG:28992','bbox':f'{x},{y},{x+1000},{y+1000}','width':2000,'height':2000,'format':'GeoTIFF'})
    n=0
    with urllib.request.urlopen(urllib.request.Request(q,headers={'User-Agent':'CC6 regional source R04'}),timeout=45) as r,p.open('xb') as f:
        dest=urllib.parse.urlparse(r.geturl());need(dest.scheme=='https' and dest.hostname=='api.ellipsis-drive.com','Onverwachte AHN redirect')
        deadline=time.monotonic()+240
        while True:
            block=r.read(65536)
            if not block:break
            n+=len(block);need(n<=REG_CAP and time.monotonic()<=deadline,'AHN responstijd/omvang overschreden');f.write(block)
    meta=reg_meta(p,x,y,.5,2000,'DTM',True)
    with tempfile.TemporaryDirectory(prefix='.mask-',dir=p.parent) as tmp:
        raw=pathlib.Path(tmp)/'mask.bin';reg_command(['gdal_translate','-strict','-of','ENVI','-ot','Float32','-co','INTERLEAVE=BSQ',str(p),str(raw)],180)
        meta.update(reg_validate_mask(raw,raw.with_suffix('.hdr'),2000))
    return {'source':q,'source_version':'AHN5','attribution':'Actueel Hoogtebestand Nederland (AHN)','source_semantics':'native 0.5 m grid request; gaps retained','meta':meta}

def reg_rgb(x,y,p):
    key=reg_key(x,y);rec=REG_SOURCE_INDEX[key];src=REG_ROOT/rec['path'];before=src.stat();need(before.st_size==rec['bytes'] and reg_hash(src)==rec['sha256'],'RGB bronhash wijkt af: '+key)
    reg_meta(src,x,y,.05,20000,'RGB')
    reg_command(['gdal_translate','-strict','-ovr','NONE','-outsize','1000','1000','-r','average','-of','GTiff','-co','TILED=YES','-co','COMPRESS=DEFLATE',str(src),str(p)],300)
    meta=reg_meta(p,x,y,1.,1000,'RGB',True);after=src.stat();need((after.st_size,after.st_mtime_ns)==(before.st_size,before.st_mtime_ns),'RGB bron gewijzigd tijdens verwerking')
    return {'source':rec['path'],'source_sha256':rec['sha256'],'source_report_sha256':REG_SOURCE_REPORT,'source_pixels_m':.05,'working_pixels_m':1.,'resampling':'average; no overviews','meta':meta}

def reg_one(base,x,y,kind):
    key=reg_key(x,y);out=base/key/kind;out.parent.mkdir(parents=True,exist_ok=True)
    if out.exists():
        need(out.is_dir() and not out.is_symlink(),'Ongeldige uitvoermap');r=json.loads((out/'receipt.json').read_text());p=out/(kind+'.tif')
        need(r['schema']==1 and r['tile']==key and r['kind']==kind and r['sha256']==reg_hash(p) and r['bytes']==p.stat().st_size,'Bestaande uitvoer wijkt af: '+key+' '+kind)
        if kind=='RGB':need(r['source_sha256']==REG_SOURCE_INDEX[key]['sha256'],'Bronidentiteit gewijzigd')
        else:need(r['source_version']=='AHN5' and r['source'].startswith(REG_AHN+'?'),'DTM bronidentiteit gewijzigd')
        return r
    need(shutil.disk_usage(base).free>=30_200_000_000,'Opslagreserve te laag')
    stage=pathlib.Path(tempfile.mkdtemp(prefix='.pending-'+key+'-'+kind+'-',dir=base));p=stage/(kind+'.tif')
    try:
        r=(reg_rgb if kind=='RGB' else reg_dtm)(x,y,p);r.update(schema=1,tile=key,kind=kind,bbox_rd=[x,y,x+1000,y+1000],bytes=p.stat().st_size,sha256=reg_hash(p),md5=reg_hash(p,'md5'),status='PASS')
        with (stage/'receipt.json').open('x') as f:json.dump(r,f,sort_keys=True,allow_nan=False);f.flush();os.fsync(f.fileno())
        need(not out.exists(),'Uitvoerconflict');stage.rename(out);return r
    except Exception as e:raise ValueError(str(e)+'; diagnostiek behouden: '+stage.name) from e

def reg_backup(base,rows):
    if not rows:return 'NOT_RUN'
    expected={}
    for r in rows:
        rel=r['tile']+'/'+r['kind']+'/'
        for n in (r['kind']+'.tif','receipt.json'):
            p=base/(rel+n);expected[rel+n]={'size':p.stat().st_size,'md5':reg_hash(p,'md5')}
    with tempfile.TemporaryDirectory(prefix='cc6-r04-',dir=str(pathlib.Path.home())) as tmp:
        listing=pathlib.Path(tmp)/'files.txt';listing.write_text('\n'.join(sorted(expected))+'\n')
        remote='drive:CC6/backup/'+str(REG_REL)
        reg_command(['rclone','copy',str(base),remote,'--files-from',str(listing),'--immutable','--checksum','--transfers','2','--checkers','4','--contimeout','15s','--timeout','90s','--retries','1'],3600)
        rows=json.loads(reg_command(['rclone','lsjson',remote,'--recursive','--files-only','--hash','--contimeout','15s','--timeout','90s','--retries','1'],180));actual={r['Path']:r for r in rows}
        for path,e in expected.items():
            a=actual.get(path,{});need(a.get('Size')==e['size'] and {k.lower():v for k,v in a.get('Hashes',{}).items()}.get('md5')==e['md5'],'Drive controle mislukt: '+path)
    return 'PASS'

def reg_worker():
    rows=[];error=None;backup='NOT_RUN';base=REG_ROOT/REG_REL;report=None;lock=None
    try:
        lock=(pathlib.Path.home()/'.cc6-migration.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        reg_set(step='Bronnen controleren',detail='GDAL, opslag en 49 RGB bronrecords')
        need(REG_ROOT.is_dir() and all(shutil.which(x) for x in ('gdalinfo','gdal_translate','rclone')),'GDAL/rclone of CC6 opslag ontbreekt')
        need(len(REG_SOURCE_INDEX)==49 and set(REG_SOURCE_INDEX)=={reg_key(*q) for q in reg_grid()},'Bronindex onvolledig')
        version=reg_command(['gdalinfo','--version'],30).strip();need(re.match(r'GDAL 3\.13\.4(?:\b|,)',version),'GDAL versie gewijzigd; controleer compatibiliteit')
        base.mkdir(parents=True,exist_ok=True)
        remaining=sum((8*1024*1024 if k=='RGB' else REG_CAP) for x,y in reg_grid() for k in ('RGB','DTM') if not (base/reg_key(x,y)/k/'receipt.json').is_file())
        need(shutil.disk_usage(base).free>=30_200_000_000+remaining,'Onvoldoende vrije opslag voor resterende bronnen plus reserve')
        dtm_blocked=False
        for x,y in reg_grid():
            for kind in ('RGB','DTM'):
                if kind=='DTM' and dtm_blocked:continue
                reg_set(step=f'Laag {len(rows)+1}/98',detail=f'{reg_key(x,y)} · {kind}: controleren of verwerken'+(' · AHN gestopt, RGB gaat door' if dtm_blocked else ''),done=len(rows))
                try:rows.append(reg_one(base,x,y,kind));reg_set(done=len(rows))
                except Exception as e:
                    if kind!='DTM':raise
                    error='DTM '+reg_key(x,y)+': '+str(e);dtm_blocked=True
                    reg_set(detail=error+' · overige AHN aanvragen gestopt; lokale RGB verwerking gaat door')
    except Exception as e:error=(error+'; ' if error else '')+str(e)
    try:
        if rows and lock is not None:
            reg_set(step='Drive kopie controleren',detail=f'{len(rows)} geverifieerde lagen; geen tijdelijke bestanden uploaden');backup=reg_backup(base,rows)
    except Exception as e:backup='INCONCLUSIVE: '+str(e)
    status='PASS' if len(rows)==98 and error is None and backup=='PASS' else 'INCONCLUSIVE'
    try:
        ev=REG_ROOT/'evidence';ev.mkdir(exist_ok=True);name='CC6_REGION_R04_'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8]+'.json.gz';report=ev/name
        data={'schema':1,'stage':'regional-source-preparation-r04','status':status,'script_sha256':sha(__file__),'source_report_sha256':REG_SOURCE_REPORT,'bbox_rd':REG_BBOX,'rd_origin':REG_ORIGIN,'rgb_working_m':1.,'ahn_dtm_m':.5,'layers':rows,'completed':len(rows),'expected':98,'error':error,'backup':backup,'gdal':locals().get('version'),'free_bytes':shutil.disk_usage(REG_ROOT).free,'scope':'regional sources only; no terrain reconstruction, buildings, rendering or CIR processing'}
        with gzip.open(report,'xt',encoding='utf-8') as f:json.dump(data,f,allow_nan=False)
        proof=backup_files([report]);need(proof=='PASS','Rapport Drive niet bevestigd: '+proof)
    except Exception as e:status='INCONCLUSIVE';error=(error+'; ' if error else '')+str(e)
    finally:
        if lock:lock.close()
    reg_set(state='success' if status=='PASS' else 'error',step='Regionale bronnen gereed' if status=='PASS' else 'Verwerking gestopt; hervatten mogelijk',detail=(error or ('98 lagen geverifieerd' if status=='PASS' else 'Drive: '+backup))+((' · '+report.name) if report else ''),done=len(rows),backup=backup)

def reg_start():
    with REG_LOCK:
        need(REG_JOB['state']!='busy','Regionale verwerking loopt al')
        REG_JOB.update(state='busy',step='Voorbereiden',detail='Bronnen en beschikbare ruimte controleren',done=0,backup='NOT_RUN',started=time.time())
    threading.Thread(target=reg_worker,daemon=True).start()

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
            stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8];p=EVIDENCE/('CC6_BABYLON_R04_'+('FEEDBACK_' if r.get('feedback') is not None else '')+r['backend']+'_'+stamp+'.json.gz');r['asset_sha256']={**FILES,'terrain':sha(TERRAIN)};r['vendor']=LOCK;r['code_sha256']=code_hashes();r['ui_revision']=REVISION;files=[]
            if data.get('screenshot'):
                s=data['screenshot'];need(s.startswith('data:image/png;base64,'),'Bad screenshot');raw=base64.b64decode(s.split(',',1)[1],validate=True);need(raw.startswith(b'\x89PNG\r\n\x1a\n'),'Bad PNG');png=p.with_name(p.name[:-8]+'.png');png.write_bytes(raw);r['screenshot_sha256']=sha(png);files.append(png)
            with gzip.open(p,'xt',encoding='utf-8') as f:json.dump(r,f,ensure_ascii=False,allow_nan=False)
            files.append(p);backup=backup_files(files)
            self.reply(200,{'file':p.name,'backup':backup})
        except Exception as e:self.reply(400,{'error':str(e)})

if __name__=='__main__':
    try:
        preflight();server,port=open_server()
        url=f'http://127.0.0.1:{port}/';print('CC6 Babylon R04: '+url,flush=True)
        if shutil.which('termux-open-url'):subprocess.Popen(['termux-open-url',url])
        if server is not None:server.serve_forever()
    except Exception as e:
        print('HOLD:',e,file=sys.stderr,flush=True)
        try:
            EVIDENCE.mkdir(exist_ok=True);p=EVIDENCE/('CC6_BABYLON_R04_PREFLIGHT_'+uuid.uuid4().hex[:8]+'.json.gz')
            with gzip.open(p,'xt',encoding='utf-8') as f:json.dump({'stage':'R03 local dependency/server preflight','status':'INCONCLUSIVE','version':VERSION,'error':str(e),'vendor':LOCK,'script_sha256':sha(__file__)},f)
            rc('copyto',str(p),'drive:CC6/evidence/'+p.name,'--immutable');print('Preflight evidence:',p,flush=True)
        except Exception as e2:print('Evidence backup failed:',e2,file=sys.stderr,flush=True)
        sys.exit(1)
