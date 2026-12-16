#!/usr/bin/env python3
"""Local-only R03 Babylon compatibility candidate; explicit dependency preflight."""
import base64, datetime, gzip, hashlib, http.server, json, math, os, errno, re, pathlib, shutil, subprocess, sys, tempfile, urllib.request, urllib.parse, uuid, zipfile
ROOT=pathlib.Path(__file__).resolve().parent
ASSET_ROOT=pathlib.Path.home()/'CC6_BABYLON_R03'
REVISION='R07E'
EVIDENCE=pathlib.Path('/storage/emulated/0/Documents/CC6/evidence')
PORT=8824; VERSION='9.40.0'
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
    need(isinstance(name,str) and re.fullmatch(r'CC6_BABYLON_R07E_FEEDBACK_(webgpu|webgl2)_\d{8}T\d{6}Z_[0-9a-f]{8}\.json\.gz',name),'Invalid receipt')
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
    raise ValueError('No free port in 8824..8831; no existing server stopped')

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

R07E_REMOTE='drive:CC6/evidence/CC6_R07E_RADION_PREVIEW_6e3bf39.zip'
R07E_ARCHIVE_SHA='5896bb7e686af8f7bf0bf6fc6a860f86d15abf329a5d4e357015055777dd329e'
R07E_FILES={"radion_land_r07e.glb":{"sha256":"fca7da5f670303ff2164833c96bea1c5f7821e0f7cedd1431eea04583899904f","bytes":4594216},"radion_buildings_r07e.glb":{"sha256":"78e0cb0a5423e8d79a11b7516762ca88f2a043d39fe2d504ccf8916821bcd720","bytes":173408}}
R07E_ROOT=None

# R07E preview asset installer. Embedded verbatim in allowlisted serve.py.
def r07e_prepare_assets(root, remote, archive_sha, expected, download=None):
    """Install the exact released GLBs; immutable local cache, private lock, no runtime downloads."""
    import fcntl
    root=pathlib.Path(root);root.mkdir(mode=0o700,parents=True,exist_ok=True)
    need(not root.is_symlink(),'R07E asset root must be a normal directory')
    target=root/archive_sha[:16];stage=root/('.stage-'+archive_sha[:16]);archive=stage/'source.zip'
    def verify(path):
        need(path.is_dir() and not path.is_symlink(),'R07E asset directory missing or invalid')
        for name,rec in expected.items():
            p=path/name;need(p.is_file() and not p.is_symlink() and p.stat().st_size==rec['bytes'] and sha(p)==rec['sha256'],'R07E asset identity conflict: '+name)
    with (root/'install.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if target.exists():verify(target);return target
        need(shutil.disk_usage(root).free>=30_200_000_000,'R07E storage reserve plus staging')
        stage.mkdir(mode=0o700,exist_ok=True);need(not stage.is_symlink(),'R07E staging path invalid')
        if archive.exists():need(archive.is_file() and not archive.is_symlink() and sha(archive)==archive_sha,'R07E partial archive conflict; preserve '+str(archive))
        else:
            print('R07E: geverifieerd RADION pakket herstellen vanaf Drive',flush=True)
            if download is None:
                subprocess.run(['rclone','copyto',remote,str(archive),'--immutable','--max-transfer','16Mi','--cutoff-mode','HARD','--contimeout','15s','--timeout','45s','--retries','1','--low-level-retries','2'],check=True,timeout=75)
            else:download(remote,archive)
            need(archive.is_file() and not archive.is_symlink() and archive.stat().st_size<=16*1024*1024 and sha(archive)==archive_sha,'R07E archive hash/size mismatch; staging retained')
        work=stage/'assets';work.mkdir(mode=0o700,exist_ok=True);need(not work.is_symlink(),'R07E staging assets invalid')
        with zipfile.ZipFile(archive) as z:
            entries=z.infolist();need(len(entries)<=16 and sum(x.file_size for x in entries)<=24*1024*1024,'R07E ZIP bounds');need(len({x.filename for x in entries})==len(entries),'R07E duplicate ZIP member');need(z.testzip() is None,'R07E ZIP CRC mismatch')
            for name,rec in expected.items():
                info=z.getinfo(name);need(info.file_size==rec['bytes'],'R07E ZIP member size mismatch: '+name);raw=z.read(info);need(hashlib.sha256(raw).hexdigest()==rec['sha256'],'R07E ZIP member hash mismatch: '+name);p=work/name
                if p.exists():need(p.is_file() and not p.is_symlink() and sha(p)==rec['sha256'],'R07E staging conflict: '+name)
                else:
                    with p.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
        verify(work);need(not target.exists(),'R07E target conflict');os.rename(work,target);verify(target)
        # Only our verified transport copy is removed; Drive source and installed assets remain.
        archive.unlink();stage.rmdir()
        print('R07E: RADION assets lokaal geverifieerd',flush=True);return target

def asset_preflight():
    global TERRAIN,LOCK,R07E_ROOT
    need(EVIDENCE.parent.is_dir() and shutil.which('rclone'),'Missing CC6 root or rclone')
    need(shutil.disk_usage(EVIDENCE.parent).free>=30_200_000_000 and shutil.disk_usage(ROOT).free>=30_200_000_000,'Insufficient 30 GB reserve plus 200 MB staging')
    R07E_ROOT=r07e_prepare_assets(pathlib.Path.home()/'CC6_R07E_ASSETS',R07E_REMOTE,R07E_ARCHIVE_SHA,R07E_FILES)
    TERRAIN=R07E_ROOT/'radion_land_r07e.glb';d=ASSET_ROOT/'vendor';d.mkdir(parents=True,exist_ok=True);lock=d/'manifest.json'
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
REG_JOB={'state':'idle','step':'Detailbronnen voorbereiden','detail':'BGT pand/waterdeel en DSM; 49 tegels','done':0,'total':147,'backup':'NOT_RUN','started':None}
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
    h=header.read_text();need(re.search(r'(?im)^\s*interleave\s*=\s*bsq\s*$',h),'ENVI interleave wijkt af')
    for key,expected in [('samples',n),('lines',n),('bands',2),('data type',4),('header offset',0)]:
        m=re.search(r'(?im)^\s*'+key+r'\s*=\s*(\d+)\s*$',h);need(m and int(m[1])==expected,'ENVI '+key+' wijkt af')
    m=re.search(r'(?im)^\s*byte order\s*=\s*([01])\s*$',h);need(m,'ENVI byte order ontbreekt');swap=(m[1]=='0')!=(sys.byteorder=='little')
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

# R05 regional preview; stdlib + already-installed GDAL CLI, no source modification.
import struct
MESH_ROOT=REG_ROOT/'derived/geodata/R05_PREVIEW'
MESH_STEP=20
MESH_N=50
MESH_INFO=None
MESH_EXPECTED={'116000_484000': {'RGB': '44455cc4fb83fec5a36448ff9ff0a3ae7608893ef6108b68a92c5c380a3e4c1a', 'DTM': '9f7598ec341188367c001448cdf2eb76c263ab66d3e6b9538b8348240b3233bc'}, '117000_484000': {'RGB': '04c24722151aa1ebe693c4e7f7d9ffd10d9f4821fa2809ed3c1febe0e875b050', 'DTM': '9ccce1d58ad0c3655a3a2474b0a70826c920f20039f4fcd82cdd127c8fb2a682'}, '116000_483000': {'RGB': '5dc1c5a30ec9d39febd558f4004bb4bed0d2f4b53d30811d3655ec27332bd355', 'DTM': '3f79a28468740e8e4e5945720ccdd6c1960e57c5874ed9f68114d69bba6a9f0b'}, '117000_483000': {'RGB': 'b1443787cdba108026042fc19961ef99d75d1bc4a0837d937d10f0d8418d3fa5', 'DTM': 'a76f888b169bce00a057eba8f4fc8792da21d6d732f3796d6bbec76feb1d02f0'}, '116000_485000': {'RGB': '44fdc8ab2573a663a98801610cc9387620ab25f351009b34a13700b5603795ea', 'DTM': 'b47b7372562bacc9035656c86b225ed15906e8f092ccddec928634f8ba10fec1'}, '115000_484000': {'RGB': 'a921bf9d1ca6c08af690b597bb146305bd107206a1bb2c26cac44560653c5530', 'DTM': '432df8a4c8ae189d496e734e8d2c2b7ac47becd69d2b864f0c1f4b216df60384'}, '117000_485000': {'RGB': '90ccdf3dbbfcadacb47433e0a779d5b2eaf6aac7722aeb97947d30fa808fc1a1', 'DTM': '12a9ee677613f8d2e41f4a9e57b54267d81100b4c41d3c9ab8e9f62d2ce40224'}, '115000_483000': {'RGB': '96f3638bdb7c8cce7f2b491f32460e8a1de95b3eeacd6813e9377107a715339c', 'DTM': '01504be37aa4f011e91156f66867978661a9f6af6126408f5cc5a24ebe28aff2'}, '115000_485000': {'RGB': '8ff6b4bd45e5226837162c7f6bc662619d1f637072fad3c541123d3f0a40128e', 'DTM': '8747be94ec7e84af8cb6341f39565ff37ac7e63edca145bab49812bce0fbdf86'}, '118000_484000': {'RGB': '6107fdd5af57615cbd9f1a378bbd35c798617db29f6e84de1df22658bec44f44', 'DTM': '15b30d4c82a8e6689ff969ff34e5c0aba184a57f38c4644104a722540a09095d'}, '116000_482000': {'RGB': '359991f7bc4b4805bed23b216bd0f34f58b951125e579a084ba49b26ed933617', 'DTM': 'f9b4867946be7ac101a081c17726a20315c095a78bce103c517d38abf78ab5ff'}, '118000_483000': {'RGB': '997584bfb55be5b2dcc99a9c84a799fa3171d91a36faee82312bb05e7e5245cb', 'DTM': '6e6cd088cd74bd844fe2d18ced40d32e43e9d616a67c418e5af1378335b90f84'}, '117000_482000': {'RGB': 'd63ff6aa2afd689d5b4285c35e3d35a38603b15ec6c94daae462540223b32214', 'DTM': '891805ee8292153ab9eaa82ac9ea29b7c37d50f48caa92280bc49dc92be068cd'}, '118000_485000': {'RGB': '2d49bc73abb7a6f2c3f6ae333aeedd6f0f3b260d4eb372535d7fb6b57bbbbcb4', 'DTM': '2d427f8233e5bc28a5f0d97bd9b709d13db9f8f7be14fa9bbea266dd5c32a3be'}, '116000_486000': {'RGB': '57f2d57422f5fa8028eb82d2b3c44a4408ccc927f6461fc6a1a2c1537e06fd78', 'DTM': 'd9be959481cc9e28489b2b58b7f75c126d0257471219bed75220b2cc7abb06c2'}, '115000_482000': {'RGB': '96b95a77f196d6f724ae8deb73a8b09faf472e5ac75a78fba859acd6039924e2', 'DTM': '6e3bef1d4110085da76d9458d37c140faf7f76a653160f67401457dcae2ef0d2'}, '114000_484000': {'RGB': '120c57635b6ff6c601f832004a2dd059ae46a4634fd6c7ba8ba3a5d32a72092d', 'DTM': 'a78eb322918bfcc5a1c38fe8da894b32cca98f28cacd464fac6044805430c0f4'}, '117000_486000': {'RGB': 'f85e85f66d698ea4b1fcdbc553695dab450e0ee4ea7120cdcde1623f73510011', 'DTM': '5760fba794282496d06fb91593de9466ad13e188050266750e76cb9bf853e75a'}, '114000_483000': {'RGB': 'eced9f0b9d968156093af4141d1ec2a0008358d970459ce4b74beb9238b26dbf', 'DTM': 'f4bbe37842b5f78a47e1fc7e71de1741141f9bfc3f1e74f7079a195a095c5277'}, '115000_486000': {'RGB': 'bc457ef1992a70ad80ca7265d87e7124977e3df57b9733a560373ec1b4a4f2b2', 'DTM': '9cc1abc4c64916a98f90f9788df6062d5274045b843eff8fc6289257bf6243db'}, '114000_485000': {'RGB': '78b6b71576b5a7fe7ca30ea0b8a2ae6e56f821394186c6b3e053dc8051913bdd', 'DTM': 'cd8137387ef7669f11a573495c05d19e3366443c1130186f13144274dc23afae'}, '118000_482000': {'RGB': 'f86192f3d643de83a1dcebb2a50d1980b2ffec3f523da96caca7c7978c992a72', 'DTM': 'd88c64d1e7e9732e0396ac2fcb95824ee13c84b0be0570f81bb9fb165b36bc69'}, '119000_484000': {'RGB': 'ad493064fafb7ac0ea307704e7aa8ef0eeae2b743bb89e06521733f0af36443e', 'DTM': 'f3bbc244a6b2b201f84b0f38a8992464d40c8f2c2084df50d7e325dee3a66234'}, '118000_486000': {'RGB': '89ea24894bd1f872682f1a4b9bbe3e5f7fe3d5f1ed87ba204a6b5fb84c74207c', 'DTM': 'b5b72d5e617291adfc6b3814302bc2e4356b6249c56bb9730648ae636ed97b16'}, '116000_481000': {'RGB': 'fb9b40304568b856afc5449d42fab3d9ecf65955d35f075fd8ebe6fbecec59db', 'DTM': '7cb8eb6f2aa9194aee114aa62089cb5abdb5b1fda5864494b13c4661ad68e585'}, '119000_483000': {'RGB': '66d4514a509f6ec1b8ca95dc8a03ff6069c9973f53c7c2125ae70775d0a911c2', 'DTM': 'b9727b7d8c0c9a1d70372e16c32f89c6059d5e3b6b7bb2edc245ee76574e64df'}, '114000_482000': {'RGB': 'e6ab09eca17a33e097d584513e1cc1e984db1bec5af37851320134838524a847', 'DTM': 'b819bc5f456535ff7c2f1965e681f00241837717d7de55b4d6e22da562c01b58'}, '117000_481000': {'RGB': '2f722afa2dceef5e75c30e68028c21832956477630ae03c39bbad3f844411e95', 'DTM': '84fff48aaab3ec7ca40d31f3cbd439ac19676382a02f97dc6e7fb5295e9d3d73'}, '119000_485000': {'RGB': '9931c4beaa2fc253882946a3a959e5f448929b710994e237fc3733c99b7196d4', 'DTM': '24ec2f684cae7a50235face32a59c43324eddc38b9422ccc912701fc7981da3b'}, '115000_481000': {'RGB': '180b35022186460eb13eb40d34d150deb23a039df0da74afd6efb8b87c2d5e52', 'DTM': 'e9234c8b9c247a1a3ba76ffbba820e713a1a872ffd0a139273dd6409c3708b5a'}, '114000_486000': {'RGB': '8a6d1c78a059f6138076dfd3a0aed8b629ed88badad590d197e4fe9e826ff40e', 'DTM': '0e65344c3db3b346a17f907f4accfb1c6e0f6745097258dad7979dd1dfad7e80'}, '116000_487000': {'RGB': '753d29a5d5097db26cfcb39c3ccc94114434f31725e1df1be13933c7d096bfad', 'DTM': '5300a78fc0f84b4c0c8bd03e29bb2e3ff9798bcb0d2cb460361dbffe794ea762'}, '113000_484000': {'RGB': '3fdb2cbb75e87cd9f9aa553a60da3fc6cddb66a7c2cb4b3c9a1d256980a343ee', 'DTM': '323d2c97ff3dbf5c58616ddcc14fb51d0210668efb98e3a91677fa2a5928b7a9'}, '117000_487000': {'RGB': '78cc1f2ea468b0d094a0949b35248004f5a7864a7eb6770e8be751840d28d820', 'DTM': '73be7adf314794f143db8772d7361bdc1dde8edb4c42a4262a1bc6a61546a0d4'}, '119000_482000': {'RGB': '81fa08bfee8b1b9710485e39e21bd22c254e418d8d11710a290bf61349714e58', 'DTM': 'fcd7036fe9c3d09b7687763632f76d06a7baba696c2f9c69208807f0db593cb5'}, '118000_481000': {'RGB': '9127577eb2082ef1e24c1fb96b2b22f62703d41aa9a444dba085d1dcb0366921', 'DTM': 'c86cfff31137207c8bd1b6340ae6231bed8cec98a0d71b43f2cfa0becd001efb'}, '113000_483000': {'RGB': '1dd7e10f813a58adefae0ea5987b1f2f28903ddd5b1e43f2ef94c33e6c7f9017', 'DTM': '85a57a3f42932c9a8a1ce1a8886c37f770602471e76afbee4821a0886179a4a6'}, '115000_487000': {'RGB': 'fd6935d07967dd3ad8407363b18aad1484dff6d4b4fc747a5f1d3956a23b9520', 'DTM': 'd04a9afee1edb7c7b80cfe867f40d951c0b380cf18ce99d749cd0fdf78253932'}, '113000_485000': {'RGB': '8180910515149eed00e5994a87f2d3cebc9673804f5133d8ee858b1d8b71b60a', 'DTM': '2c1aa619acd94cc907b1123e3271b7a53e06419cefe99d6f27659c279123f92c'}, '119000_486000': {'RGB': 'a86a912fb57d6a862b690627898dfd6e7911541cc5ff513bde5df42ec74835f4', 'DTM': 'ea3af62e409f824208a53eae1334be317e76005373cee0784ad8adffd0f454bc'}, '114000_481000': {'RGB': 'e8ee8d372d691fbac1bd0ea83ddb982af702779ce6996c70f7a1d286aa28c5eb', 'DTM': '835a66f3d648bc0e054334f1c5731c80d46a48252e7121bdd2348d104072ede6'}, '118000_487000': {'RGB': 'f121295221154b2b4eec7181eb59c1fb89bd18de7b4852ed116546b8c58feb2b', 'DTM': 'f36f61dcd6f35c56722035fc552fa8e2794022459a6ccb9061088954e6e24124'}, '113000_482000': {'RGB': '46241efae7f3d8fbd7eccc33963b0fb8457cf830f1a4ff893e68c2a7508d85c3', 'DTM': 'ee2541f94e7d7e55a7cf618b1f34714e22d52df7e827d723489062adac8b2236'}, '114000_487000': {'RGB': '3d3278dd80779aa4c0386b25f56a3c75f717a284a59cb7e64dd5dfb821261b4d', 'DTM': 'a5aa088e73a112cfd06010dab996168f41fc1e39e9945996021226567cc115e0'}, '113000_486000': {'RGB': '1dab1444dcb94c1c8be35472fd1c514a5589f118da0bf216f0dc8a0544314dae', 'DTM': '191bdf3fced8058c615bf852490893e6c07fc7ddbdaf0e3d86edc959909c959b'}, '119000_481000': {'RGB': 'be112fe5e4fd3adaacda8ca3b9bdc251e072cbcb75033fda0010b20530e13ef7', 'DTM': '665833ef6111f627e33b2c7b62867f385ebba18798a0c07831f88f0d9401f20b'}, '119000_487000': {'RGB': 'aacc178ca4c9e3bbf6e682d60605e3e41533b06eaef7ca6c5c7ecf3c5e27491c', 'DTM': 'd2b835e60f957b35b7a27ad0b6c1498ee372a7f5c013a4482b2ac3b8e90d9b9f'}, '113000_481000': {'RGB': '7c66a3a4fb0a2db8bd89644e3b35252284b6edd1077b7656293df923605b0d89', 'DTM': '02a622db3000700ec304b48b23d1e80d267badb5e5cff4cd3a3656be3a746e9d'}, '113000_487000': {'RGB': '5fe2ddc22929a29d99e4bbfb1f2653d67b99533f2954cf030a633c1a89fb96cc', 'DTM': 'd9cb854324db18d6f4580b916422ce8a4adfe39e5fb979dbffe0c3b4dcfa1694'}}
MESH_REPORT_SHA='60b3f9896ae1373a247381fb7ebbb46306aed04f32f4b00d64ce5d9b0eb29723'

def mesh_read(base,tile,kind):
    p=base/tile/kind/(kind+'.tif'); receipt=p.parent/'receipt.json'
    expected=MESH_EXPECTED[tile][kind]
    need(p.is_file() and not p.is_symlink() and receipt.is_file(),'Bron ontbreekt: '+tile+' '+kind)
    r=json.loads(receipt.read_text());need(r['sha256']==expected and r['tile']==tile and r['kind']==kind and r['status']=='PASS' and reg_hash(p)==expected,'Bronhash wijkt af: '+tile+' '+kind)
    return p

def mesh_native_read(dtm,rgb,tmp):
    # ENVI one band: 50x50 area means. GDAL honors source NaN nodata.
    raw=tmp/'height.bin';jpg=tmp/'color.jpg'
    reg_command(['gdal_translate','-q','-of','ENVI','-b','1','-ot','Float32','-outsize','50','50','-r','average','-ovr','NONE',str(dtm),str(raw)],120)
    header=(tmp/'height.hdr').read_text().lower()
    for key,val in [('samples',50),('lines',50),('bands',1),('data type',4),('header offset',0)]:need(re.search(r'(?m)^'+key+r'\s*=\s*'+str(val)+r'\s*$',header),'ENVI '+key)
    endian=re.search(r'(?m)^byte order\s*=\s*([01])\s*$',header);need(endian is not None,'ENVI byte order')
    b=raw.read_bytes();need(len(b)==10000,'ENVI byte count')
    heights=struct.unpack(('<' if endian.group(1)=='0' else '>')+'2500f',b)
    # GDAL may retain or set a finite nodata marker; never interpret that as height.
    nodata=re.search(r'(?m)^data ignore value\s*=\s*([^\n]+)',header)
    if nodata:
        v=float(nodata.group(1));heights=tuple(float('nan') if h==v else h for h in heights)
    reg_command(['gdal_translate','-q','-of','JPEG','-outsize','500','500','-r','average','-ovr','NONE','-co','QUALITY=90',str(rgb),str(jpg)],120)
    return heights,jpg.read_bytes()

def mesh_build(tiles,read,output,progress=lambda *a:None):
    # tiles are (x,y) RD lower left. Global shared vertices prevent tile cracks.
    xmin=min(x for x,y in tiles);xmax=max(x for x,y in tiles)+1000;ymin=min(y for x,y in tiles);ymax=max(y for x,y in tiles)+1000
    cols=(xmax-xmin)//20;rows=(ymax-ymin)//20
    need(len(tiles)*2500==cols*rows and len(set(tiles))==len(tiles),'Nonrectangular tile coverage')
    cell=[float('nan')]*(cols*rows);images={};measured=0
    for i,(x,y) in enumerate(tiles):
        heights,jpg=read(x,y);need(len(heights)==2500 and jpg[:2]==b'\xff\xd8' and jpg[-2:]==b'\xff\xd9','Invalid tile')
        ox=(x-xmin)//20;oz=(ymax-y-1000)//20;images[(x,y)]=jpg
        for z in range(50):
            v=heights[z*50:(z+1)*50];need(all(math.isnan(h) or math.isfinite(h) and -100<h<200 for h in v),'Invalid height')
            measured+=sum(math.isfinite(h) for h in v);cell[(oz+z)*cols+ox:(oz+z)*cols+ox+50]=v
        progress(i+1,len(tiles)*2,'Luchtfoto en hoogte samplen')
    stride=cols+1;verts=[float('nan')]*((rows+1)*stride);support=[0]*len(verts)
    for z in range(rows+1):
        for x in range(cols+1):
            v=[cell[j*cols+i] for j in (z-1,z) for i in (x-1,x) if 0<=j<rows and 0<=i<cols and math.isfinite(cell[j*cols+i])]
            if v:verts[z*stride+x]=sum(v)/len(v);support[z*stride+x]=len(v)
    doc={'asset':{'version':'2.0','generator':'CC6 regional measured-support preview R05'},'extensionsUsed':['KHR_materials_unlit'],'scene':0,'scenes':[{'nodes':[]}],'nodes':[],'meshes':[],'materials':[],'textures':[],'images':[],'samplers':[{'magFilter':9729,'minFilter':9987,'wrapS':33071,'wrapT':33071}],'bufferViews':[],'accessors':[],'buffers':[{}]};blob=bytearray();counts=[]
    def buf(b,target=None):
        while len(blob)%4:blob.append(0)
        n=len(doc['bufferViews']);r={'buffer':0,'byteOffset':len(blob),'byteLength':len(b)}
        if target:r['target']=target
        doc['bufferViews'].append(r);blob.extend(b);return n
    def acc(values,fmt,type_,target,dim,bounds=False):
        n=len(doc['accessors']);r={'bufferView':buf(struct.pack('<'+str(len(values))+fmt,*values),target),'componentType':5126 if fmt=='f' else 5123,'count':len(values)//dim,'type':type_}
        if bounds:r.update(min=[min(values[i::dim]) for i in range(dim)],max=[max(values[i::dim]) for i in range(dim)])
        doc['accessors'].append(r);return n
    for i,(x,y) in enumerate(tiles):
        ox=(x-xmin)//20;oz=(ymax-y-1000)//20;pos=[];uv=[];idx=[];mapping={}
        def vertex(lx,lz):
            key=(lx,lz)
            if key not in mapping:
                h=verts[(oz+lz)*stride+ox+lx];need(math.isfinite(h),'Unsupported vertex');mapping[key]=len(pos)//3
                pos.extend([x+lx*20-REG_ORIGIN[0],h,REG_ORIGIN[1]-(y+1000-lz*20)]);uv.extend([lx/50,lz/50])
            return mapping[key]
        for z in range(50):
            for xx in range(50):
                # No surface over cells with no measured samples; no hidden fill or extrapolation.
                if not math.isfinite(cell[(oz+z)*cols+ox+xx]):continue
                a,b,c,d=vertex(xx,z),vertex(xx+1,z),vertex(xx,z+1),vertex(xx+1,z+1);idx.extend([a,c,b,b,c,d])
        if idx:
            mat=len(doc['materials']);im=len(doc['images']);doc['images'].append({'bufferView':buf(images[(x,y)]),'mimeType':'image/jpeg'});doc['textures'].append({'source':im,'sampler':0});doc['materials'].append({'pbrMetallicRoughness':{'baseColorTexture':{'index':im},'metallicFactor':0,'roughnessFactor':1},'extensions':{'KHR_materials_unlit':{}}})
            primitive={'attributes':{'POSITION':acc(pos,'f','VEC3',34962,3,True),'TEXCOORD_0':acc(uv,'f','VEC2',34962,2)},'indices':acc(idx,'H','SCALAR',34963,1),'material':mat};m=len(doc['meshes']);doc['meshes'].append({'primitives':[primitive],'name':f'{x}_{y}'});doc['scenes'][0]['nodes'].append(len(doc['nodes']));doc['nodes'].append({'mesh':m})
        counts.append({'tile':f'{x}_{y}','triangles':len(idx)//3,'vertices':len(pos)//3});progress(len(tiles)+i+1,len(tiles)*2,'Gedeelde terreinmesh opbouwen')
    while len(blob)%4:blob.append(0)
    doc['buffers'][0]['byteLength']=len(blob);j=json.dumps(doc,separators=(',',':'),allow_nan=False).encode();j+=b' '*(-len(j)%4)
    with output.open('xb') as f:f.write(struct.pack('<4sII',b'glTF',2,12+8+len(j)+8+len(blob)));f.write(struct.pack('<I4s',len(j),b'JSON'));f.write(j);f.write(struct.pack('<I4s',len(blob),b'BIN\0'));f.write(blob);f.flush();os.fsync(f.fileno())
    return {'bbox_rd':[xmin,ymin,xmax,ymax],'origin':REG_ORIGIN,'step_m':20,'texture_pixel_m':2,'total_cells':cols*rows,'supported_cells':measured,'missing_cells':cols*rows-measured,'triangles':sum(c['triangles'] for c in counts),'tiles':counts,'scope':'20m area-mean preview only; omit unsupported cells, shared corner means; not reconstructed DTM, water/buildings/film quality NOT_RUN'}

def mesh_receipt():
    p=MESH_ROOT/'report.json';g=MESH_ROOT/'region.glb'
    if not p.is_file() or not g.is_file():return None
    r=json.loads(p.read_text());need(r['source_report_sha256']==MESH_REPORT_SHA and r['sha256']==reg_hash(g) and r['bytes']==g.stat().st_size and r['triangles']>0,'Regional mesh integrity');return r

def mesh_worker():
    global MESH_INFO
    lock=None;tmp=None;error=None;report=None
    try:
        lock=(pathlib.Path.home()/'.cc6-migration.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(shutil.disk_usage(REG_ROOT).free>=31_000_000_000,'Opslagreserve onvoldoende')
        old=mesh_receipt()
        if old:report=old
        else:
            need(not MESH_ROOT.exists(),'Onvolledige meshmap; behoud voor diagnose')
            tmp=pathlib.Path(tempfile.mkdtemp(prefix='R05_candidate_',dir=MESH_ROOT.parent));base=REG_ROOT/REG_REL
            def read(x,y):
                k=reg_key(x,y);d=mesh_read(base,k,'DTM');r=mesh_read(base,k,'RGB')
                with tempfile.TemporaryDirectory(dir=tmp) as t:return mesh_native_read(d,r,pathlib.Path(t))
            def progress(n,total,label):reg_set(done=n,step=label,detail=f'{n}/{total} stappen')
            g=tmp/'region.glb';report=mesh_build(reg_grid(),read,g,progress);report.update(schema=1,source_report_sha256=MESH_REPORT_SHA,sha256=reg_hash(g),bytes=g.stat().st_size,script_sha256=sha(__file__),status='PASS_CPU_PREVIEW_ONLY')
            need(report['bbox_rd']==list(REG_BBOX) and report['triangles']>0,'Regionale dekking ontbreekt')
            (tmp/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');need(not MESH_ROOT.exists(),'Meshmap bestaat');tmp.rename(MESH_ROOT);tmp=None
        with REG_LOCK:MESH_INFO=report
        reg_set(step='Drive reservekopie opslaan',done=98,detail='Gevalideerde regionale preview')
        for f in (MESH_ROOT/'region.glb',MESH_ROOT/'report.json'):
            remote='drive:CC6/backup/derived/geodata/R05_PREVIEW/'+f.name
            rc('copyto',str(f),remote,'--immutable')
            m=json.loads(rc('lsjson',remote,'--stat','--hash'))
            need(m['Size']==f.stat().st_size and {k.lower():v for k,v in m['Hashes'].items()}['md5']==reg_hash(f,'md5'),'Mesh reservekopie niet bevestigd')
        EVIDENCE.mkdir(exist_ok=True);p=EVIDENCE/('CC6_REGION_MESH_R05_'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8]+'.json.gz')
        with gzip.open(p,'xt') as f:json.dump(report,f,allow_nan=False)
        backup=backup_files([p]);need(backup=='PASS','Drive bewijs niet bevestigd: '+backup)
        reg_set(state='success',step='Regionale preview gereed',detail=f"{report['triangles']} driehoeken; {report['missing_cells']} ontbrekende 20m cellen",done=98,backup=backup)
    except Exception as e:
        error=str(e);reg_set(state='error',step='Mesh gestopt',detail=error,backup='INCONCLUSIVE')
        try:
            EVIDENCE.mkdir(exist_ok=True);p=EVIDENCE/('CC6_REGION_MESH_R05_ERROR_'+uuid.uuid4().hex[:8]+'.json.gz')
            with gzip.open(p,'xt') as f:json.dump({'status':'INCONCLUSIVE','error':error,'script_sha256':sha(__file__),'source_report_sha256':MESH_REPORT_SHA},f)
            backup_files([p])
        except Exception:pass
    finally:
        if lock:lock.close()

def mesh_start():
    with REG_LOCK:
        need(REG_JOB['state']!='busy','Verwerking loopt al');REG_JOB.update(state='busy',step='Regionale preview voorbereiden',detail='98 bestaande bronlagen controleren',done=0,backup='NOT_RUN',started=time.time())
    threading.Thread(target=mesh_worker,daemon=True).start()


def mesh_status():
    with REG_LOCK:
        return {**REG_JOB,'mesh':None if MESH_INFO is None else {k:MESH_INFO[k] for k in ('sha256','triangles','missing_cells','total_cells','bytes','bbox_rd')}}

def mesh_init():
    global MESH_INFO
    try:
        MESH_INFO=mesh_receipt()
        if MESH_INFO:reg_set(state='idle',step='Regionale preview beschikbaar',detail='Lokaal geverifieerd; reservekopie opnieuw controleren indien nodig',done=98,backup='NOT_RUN')
        else:reg_set(state='idle',step='Bronnen gereed · mesh nog niet gemaakt',detail='98 bronlagen op R04 bewijs; maak een inspectiemesh',done=0,backup='NOT_RUN')
    except Exception as e:reg_set(state='error',step='Meshcontrole mislukt',detail=str(e),backup='INCONCLUSIVE')

# R06 independent regional building/water/DSM source acquisition. Reuses proven RD grid and R04 validator.
DETAIL_REL=pathlib.Path('derived/geodata/R06_SOURCES')
DETAIL_KINDS=('pand','waterdeel','DSM')
DETAIL_TOTAL=147
DETAIL_DSM='https://api.ellipsis-drive.com/v3/ogc/wcs/a4a8a27b-e36e-4dd5-a75b-f7b6c18d33ec'
DETAIL_COVERAGE='fc9d369f-94ca-4373-8281-a6854edb67c9'
DETAIL_BGT='https://api.pdok.nl/kadaster/bgt/ogc/v1/collections/'
DETAIL_RD='http://www.opengis.net/def/crs/EPSG/0/28992'
DETAIL_LIMIT=500
DETAIL_CAP={'pand':32*1024*1024,'waterdeel':64*1024*1024,'DSM':64*1024*1024}
# BGT water geometry can contain very long rings. Keep records intact and bound every attempt.
DETAIL_WATER_ATTEMPTS=((25,8*1024*1024),(5,8*1024*1024),(1,32*1024*1024))
class DetailTileLimit(ValueError):pass
class DetailPageLimit(DetailTileLimit):pass

def detail_json(obj):return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def detail_active(f):
    p=f.get('properties') or {};need(all(k in p for k in ('eind_registratie','termination_date','status','plus_status')),'BGT statusvelden ontbreken')
    return p['eind_registratie'] is None and p['termination_date'] is None and p['status']=='bestaand' and p['plus_status'] in (None,'bestaand')

def detail_polygon(f,bbox):
    g=f.get('geometry') or {};c=g.get('coordinates');typ=g.get('type');need(typ in ('Polygon','MultiPolygon') and isinstance(c,list) and c,'BGT polygoon verwacht')
    lo=[float('inf')]*2;hi=[-float('inf')]*2
    for p in ([c] if typ=='Polygon' else c):
        need(isinstance(p,list) and p,'Lege polygoon')
        for ring in p:
            need(isinstance(ring,list) and len(ring)>=4 and ring[0]==ring[-1],'Ongeldige ring')
            for v in ring:
                need(isinstance(v,list) and len(v)>=2 and all(type(n) in (float,int) and math.isfinite(n) for n in v[:2]),'Ongeldige coordinaat')
                x,y=v[:2];need(0<=x<=300000 and 280000<=y<=630000,'RD coordinaten niet plausibel');lo[0]=min(lo[0],x);lo[1]=min(lo[1],y);hi[0]=max(hi[0],x);hi[1]=max(hi[1],y)
    need(hi[0]>=bbox[0] and lo[0]<=bbox[2] and hi[1]>=bbox[1] and lo[1]<=bbox[3],'BGT object buiten tegel')

def detail_request(url,path,cap=8*1024*1024):
    u=urllib.parse.urlparse(url);need((u.scheme,u.netloc,u.path)==('https','api.pdok.nl',path),'Onverwachte BGT vervolg URL')
    req=urllib.request.Request(url,headers={'User-Agent':'CC6 regional sources R06','Accept':'application/geo+json, application/json'})
    with urllib.request.urlopen(req,timeout=45) as r:
        v=urllib.parse.urlparse(r.geturl());need((v.scheme,v.netloc,v.path)==(u.scheme,u.netloc,u.path),'Onverwachte BGT redirect')
        crs=r.headers.get('Content-Crs');need(not crs or crs.strip('<> ')==DETAIL_RD,'BGT response CRS wijkt af')
        data=r.read(cap+1)
        if len(data)>cap:raise DetailPageLimit('BGT pagina te groot (limiet '+str(cap)+' bytes)')
    return json.loads(data),len(data),crs

def detail_collect(kind,bbox,get=None):
    attempts=DETAIL_WATER_ATTEMPTS if kind=='waterdeel' else ((DETAIL_LIMIT,8*1024*1024),)
    failures=[]
    for limit,cap in attempts:
        fetch=get if get is not None else lambda url,path:detail_request(url,path,cap)
        try:
            result=detail_collect_pages(kind,bbox,fetch,limit,cap)
            result['page_limit']=limit;result['page_byte_limit']=cap;result['rejected_attempts']=failures
            return result
        except DetailPageLimit as e:
            failures.append({'limit':limit,'cap':cap,'error':str(e)})
    raise DetailTileLimit('BGT pagina blijft te groot na begrensde pogingen: '+str(failures))

def detail_collect_pages(kind,bbox,get,limit,cap):
    endpoint=DETAIL_BGT+kind+'/items';path=urllib.parse.urlparse(endpoint).path
    url=endpoint+'?'+urllib.parse.urlencode({'f':'json','limit':limit,'bbox':','.join(map(str,bbox)),'bbox-crs':DETAIL_RD,'crs':DETAIL_RD})
    features=[];pages=[];seen=set();fingerprints=set();matched=set();total=0;current=[]
    while url:
        need(url not in seen,'BGT pagineringslus')
        if len(pages)>=(2048 if kind=='waterdeel' else 64):raise DetailTileLimit('BGT paginalimiet per tegel')
        seen.add(url)
        u=urllib.parse.urlparse(url);need((u.scheme,u.netloc,u.path)==('https','api.pdok.nl',path),'Onverwachte BGT vervolg URL')
        doc,n,crs=get(url,path)
        if n>cap:raise DetailPageLimit('BGT pagina te groot')
        total+=n
        if total>DETAIL_CAP[kind]:raise DetailTileLimit('BGT laag te groot (limiet '+str(DETAIL_CAP[kind])+' bytes)')
        fs=doc.get('features');need(doc.get('type')=='FeatureCollection' and isinstance(fs,list) and len(fs)<=limit,'Ongeldige FeatureCollection of paginagrootte')
        need('numberReturned' not in doc or str(doc['numberReturned'])==str(len(fs)),'BGT aantal wijkt af')
        for f in fs:
            detail_polygon(f,bbox);h=hashlib.sha256(detail_json(f)).hexdigest();need(h not in fingerprints,'Dubbel BGT record binnen tegel');fingerprints.add(h);features.append(f)
            if detail_active(f):current.append((f.get('properties') or {}).get('lokaal_id'))
        m=doc.get('numberMatched');
        if (type(m) is int and m>=0) or (isinstance(m,str) and m.isdigit()):matched.add(int(m))
        nxt=[x['href'] for x in doc.get('links',[]) if x.get('rel')=='next' and isinstance(x.get('href'),str)]
        need(len(nxt)<=1 and (fs or not nxt),'BGT onduidelijke paginering')
        pages.append({'url':url,'returned':len(fs),'number_matched':m,'bytes':n,'content_crs':crs,'features_sha256':hashlib.sha256(detail_json(fs)).hexdigest()})
        url=urllib.parse.urljoin(url,nxt[0]) if nxt else None
    need(len(matched)<=1 and (not matched or len(features)==next(iter(matched))),'BGT bronaantal wijkt af')
    need(all(isinstance(x,str) and x for x in current) and len(set(current))==len(current),'BGT actieve ID ontbreekt of dubbel binnen tegel')
    # Across tiles, IDs can repeat because features intersect multiple bounding boxes; defer deduplication to masks.
    return {'schema':1,'kind':kind,'bbox_rd':bbox,'source':endpoint,'requested_crs':DETAIL_RD,'features':features,'active_ids':current,'count':len(features),'current':len(current),'pages':pages,'coverage':'PASS' if matched else 'INCONCLUSIVE','source_total':next(iter(matched)) if matched else None,'geometry_scope':'ring structure, RD plausibility; topology not independently checked'}

def detail_dsm(x,y,p):
    url=DETAIL_DSM+'?'+urllib.parse.urlencode({'service':'WCS','version':'1.0.0','request':'GetCoverage','coverage':DETAIL_COVERAGE,'crs':'EPSG:28992','response_crs':'EPSG:28992','bbox':f'{x},{y},{x+1000},{y+1000}','width':2000,'height':2000,'format':'GeoTIFF'})
    n=0
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'CC6 regional sources R06'}),timeout=45) as r,p.open('xb') as f:
        v=urllib.parse.urlparse(r.geturl());need(v.scheme=='https' and v.hostname=='api.ellipsis-drive.com','Onverwachte DSM redirect');end=time.monotonic()+240
        while True:
            data=r.read(65536)
            if not data:break
            n+=len(data);need(n<=DETAIL_CAP['DSM'] and time.monotonic()<=end,'DSM omvang/tijd overschreden');f.write(data)
    meta=reg_meta(p,x,y,.5,2000,'DTM',True)
    with tempfile.TemporaryDirectory(prefix='.mask-',dir=p.parent) as tmp:
        raw=pathlib.Path(tmp)/'mask.bin';reg_command(['gdal_translate','-strict','-of','ENVI','-ot','Float32','-co','INTERLEAVE=BSQ',str(p),str(raw)],180)
        meta.update(reg_validate_mask(raw,raw.with_suffix('.hdr'),2000))
    return {'source':url,'source_version':'AHN5','attribution':'Actueel Hoogtebestand Nederland (AHN)','meta':meta,'coverage':'PASS','scope':'DSM surface, not ground; missing heights retained'}

def detail_name(kind):return 'DSM.tif' if kind=='DSM' else kind+'.json.gz'
def detail_one(base,x,y,kind):
    key=reg_key(x,y);out=base/key/kind;box=[x,y,x+1000,y+1000];name=detail_name(kind)
    if out.exists():
        need(out.is_dir() and not out.is_symlink(),'Bronmap ongeldig');r=json.loads((out/'receipt.json').read_text());p=out/name
        need(r.get('schema')==1 and r.get('kind')==kind and r.get('tile')==key and r.get('bbox_rd')==box and r.get('status')=='PASS' and r.get('sha256')==reg_hash(p) and r.get('bytes')==p.stat().st_size,'Bestaande bron wijkt af: '+key+' '+kind)
        need(r.get('source','').startswith(DETAIL_DSM+'?') if kind=='DSM' else r.get('source')==DETAIL_BGT+kind+'/items','Bronidentiteit wijkt af');return r
    need(shutil.disk_usage(base).free>=30_200_000_000+DETAIL_CAP[kind],'Opslagreserve te laag');out.parent.mkdir(parents=True,exist_ok=True)
    stage=pathlib.Path(tempfile.mkdtemp(prefix='.pending-'+key+'-'+kind+'-',dir=base));p=stage/name
    try:
        if kind=='DSM':r=detail_dsm(x,y,p)
        else:
            d=detail_collect(kind,box);r={k:d[k] for k in ('source','count','current','coverage','source_total','geometry_scope')};r['pages']=len(d['pages']);r['page_limit']=d.get('page_limit');r['page_byte_limit']=d.get('page_byte_limit');r['rejected_attempts']=d.get('rejected_attempts',[]);r['features_sha256']=hashlib.sha256(detail_json(d['features'])).hexdigest()
            with p.open('xb') as f:f.write(gzip.compress(detail_json(d),mtime=0))
        r.update(schema=1,tile=key,kind=kind,bbox_rd=box,status='PASS',sha256=reg_hash(p),md5=reg_hash(p,'md5'),bytes=p.stat().st_size)
        with (stage/'receipt.json').open('x') as f:json.dump(r,f,sort_keys=True,allow_nan=False);f.flush();os.fsync(f.fileno())
        need(not out.exists(),'Uitvoerconflict');stage.rename(out);return r
    except DetailTileLimit as e:raise DetailTileLimit(str(e)+'; diagnostiek behouden: '+stage.name) from e
    except Exception as e:raise ValueError(str(e)+'; diagnostiek behouden: '+stage.name) from e

def detail_backup(base,rows):
    if not rows:return 'NOT_RUN'
    expected={}
    for r in rows:
        for n in (detail_name(r['kind']),'receipt.json'):
            rel=r['tile']+'/'+r['kind']+'/'+n;p=base/rel;expected[rel]=(p.stat().st_size,reg_hash(p,'md5'))
    with tempfile.TemporaryDirectory(prefix='cc6-r06-',dir=str(pathlib.Path.home())) as tmp:
        listing=pathlib.Path(tmp)/'files.txt';listing.write_text('\n'.join(sorted(expected))+'\n');remote='drive:CC6/backup/'+str(DETAIL_REL)
        reg_command(['rclone','copy',str(base),remote,'--files-from',str(listing),'--immutable','--checksum','--transfers','2','--checkers','4','--contimeout','15s','--timeout','90s','--retries','1'],3600)
        docs=json.loads(reg_command(['rclone','lsjson',remote,'--recursive','--files-only','--hash','--contimeout','15s','--timeout','90s','--retries','1'],180));actual={r['Path']:r for r in docs}
        for rel,(size,md5) in expected.items():
            a=actual.get(rel,{});need(a.get('Size')==size and {k.lower():v for k,v in a.get('Hashes',{}).items()}.get('md5')==md5,'Drive controle mislukt: '+rel)
    return 'PASS'

def detail_worker():
    rows=[];errors=[];blocked=set();backup='NOT_RUN';lock=None;owned=False;proof=None;base=REG_ROOT/DETAIL_REL
    try:
        lock=(pathlib.Path.home()/'.cc6-migration.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);owned=True
        need(MESH_INFO is not None,'R05 preview ontbreekt; herstel eerst R05');need(all(shutil.which(x) for x in ('gdalinfo','gdal_translate','rclone')),'GDAL/rclone ontbreekt')
        version=reg_command(['gdalinfo','--version'],30).strip();need(re.match(r'GDAL 3\.13\.4(?:\b|,)',version),'GDAL versie gewijzigd')
        base.mkdir(parents=True,exist_ok=True)
        remaining=sum(DETAIL_CAP[k] for x,y in reg_grid() for k in DETAIL_KINDS if not (base/reg_key(x,y)/k/'receipt.json').is_file());need(shutil.disk_usage(base).free>=30_500_000_000+remaining,'Onvoldoende opslagreserve plus worst-case bronbudget')
        tasks=[(x,y,k) for x,y in reg_grid() for k in DETAIL_KINDS]
        # Validate completed local files first; only missing layers need a network request.
        cached=[t for t in tasks if (base/reg_key(*t[:2])/t[2]/'receipt.json').is_file()]
        existing=set(cached);missing=[t for t in tasks if t not in existing]
        reg_set(step='Bestaande bronlagen controleren',detail=f'{len(cached)} lokale ontvangstbewijzen; {len(missing)} nog nodig',done=0)
        for x,y,k in cached+missing:
            reuse=(x,y,k) in existing
            if k in blocked and not reuse:continue
            reg_set(step=f'{len(rows)+1}/{DETAIL_TOTAL} · {k}',detail=reg_key(x,y)+(' · lokale bron verifiëren' if reuse else ' · ontbrekende bron ophalen')+(' · gestopte bronnen: '+', '.join(sorted(blocked)) if blocked else ''),done=len(rows))
            try:rows.append(detail_one(base,x,y,k));reg_set(done=len(rows))
            except DetailTileLimit as e:
                # Size/record limits are local to this tile. Do not lose other water tiles.
                errors.append({'kind':k,'tile':reg_key(x,y),'error':str(e),'scope':'tile'})
            except Exception as e:blocked.add(k);errors.append({'kind':k,'tile':reg_key(x,y),'error':str(e),'scope':'source'})
    except Exception as e:errors.append({'kind':'preflight','error':str(e)})
    if rows and owned:
        try:reg_set(step='Drive reservekopie controleren',detail=f'{len(rows)} bronlagen'+(f' · {len(errors)} bronfouten · '+str(errors[0]) if errors else ''),backup='BUSY');backup=detail_backup(base,rows)
        except Exception as e:backup='INCONCLUSIVE: '+str(e)
    acquisition='PASS' if len(rows)==DETAIL_TOTAL and not errors and backup=='PASS' else 'INCONCLUSIVE'
    coverage='PASS' if acquisition=='PASS' and all(r['coverage']=='PASS' for r in rows) else 'INCONCLUSIVE'
    try:
        EVIDENCE.mkdir(exist_ok=True);proof=EVIDENCE/('CC6_REGION_SOURCES_R06_'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8]+'.json.gz')
        report={'schema':1,'stage':'regional-detail-sources-r06','status':acquisition,'source_coverage':coverage,'script_sha256':sha(__file__),'r05_sha256':MESH_INFO['sha256'] if MESH_INFO else None,'bbox_rd':list(REG_BBOX),'layers':rows,'completed':len(rows),'expected':DETAIL_TOTAL,'errors':errors,'backup':backup,'gdal':locals().get('version'),'free_bytes':shutil.disk_usage(REG_ROOT).free,'scope':'BGT pand/waterdeel raw records + active IDs and AHN5 DSM; no topology, cross-tile deduplication, masks, reconstruction or mesh acceptance'}
        with gzip.open(proof,'xt') as f:json.dump(report,f,allow_nan=False)
        need(backup_files([proof])=='PASS','Drive eindrapport niet bevestigd')
    except Exception as e:acquisition='INCONCLUSIVE';errors.append({'kind':'proof','error':str(e)})
    finally:
        if lock:lock.close()
    reg_set(state='success' if acquisition=='PASS' else 'error',step='Detailbronnen gereed' if acquisition=='PASS' else 'Bronverwerking onvolledig · hervatten',detail=f'{len(rows)}/{DETAIL_TOTAL} · brondekking {coverage} · '+(str(errors[0]) if errors else 'Geen uitvoerfouten')+(' · '+proof.name if proof else ''),done=len(rows),backup=backup)

def detail_start():
    with REG_LOCK:
        need(MESH_INFO is not None,'R05 regionale mesh ontbreekt');need(REG_JOB['state'] not in ('busy','success'),'Bronnen al gereed of verwerking loopt');REG_JOB.update(state='busy',step='Detailbronnen voorbereiden',detail='Gebouwen, water en DSM',done=0,total=DETAIL_TOTAL,backup='NOT_RUN',started=time.time())
    threading.Thread(target=detail_worker,daemon=True).start()

def detail_status():
    s=mesh_status()
    need(type(s['done']) is int and s['total']==DETAIL_TOTAL and 0<=s['done']<=DETAIL_TOTAL,'Ongeldige detailteller: '+str((s['done'],s['total'])))
    need(s['state'] in ('idle','busy','success','error'),'Ongeldige detailstatus: '+str(s['state']))
    return {**s,'schema':1,'revision':REVISION,'phase':'detail-sources'}

def r07e_restore_source_status():
    # Reuse the exact accepted R06 acquisition report; check local presence and sizes.
    # This is not a new full source hash scan, nor a new BGT coverage audit.
    p=EVIDENCE/'CC6_REGION_SOURCES_R06_20261216T022209Z_5ff0c8de.json.gz'
    if not p.is_file():return False
    need(sha(p)=='4fdc9bade1d02b5aa33fce828301e9957d2316fa4c57802f9c3764f799eab2c4','R06 acquisition report identity conflict')
    with gzip.open(p,'rt') as f:r=json.load(f)
    need(r['status']==r['backup']=='PASS' and r['completed']==r['expected']==DETAIL_TOTAL and not r['errors'] and r['r05_sha256']==MESH_INFO['sha256'],'R06 acquisition proof mismatch')
    keys={(reg_key(x,y),k) for x,y in reg_grid() for k in DETAIL_KINDS}
    need(len(r['layers'])==DETAIL_TOTAL and {(x['tile'],x['kind']) for x in r['layers']}==keys,'R06 acquisition scope mismatch')
    for row in r['layers']:
        d=REG_ROOT/DETAIL_REL/row['tile']/row['kind'];src=d/detail_name(row['kind'])
        if not(src.is_file() and src.stat().st_size==row['bytes'] and (d/'receipt.json').is_file()):return False
    reg_set(state='success',total=DETAIL_TOTAL,done=DETAIL_TOTAL,step='147 bronlagen eerder geverifieerd',detail='Historisch R06 bewijs en lokale aanwezigheid/grootte gecontroleerd; onafhankelijke BGT audit PASS; geen nieuwe bronverwerving',backup='PASS')
    return True

def detail_init():
    global MESH_INFO
    MESH_INFO=None
    mesh_init()
    if MESH_INFO is None:
        previous=reg_snapshot()
        reg_set(state='error',total=DETAIL_TOTAL,done=0,step='R05 preview niet beschikbaar',detail=previous['detail'],backup='NOT_RUN')
    else:
        reg_set(state='idle',total=DETAIL_TOTAL,done=0,step='Eerdere bronverwerving lokaal nog niet bevestigd',detail='Geen automatische bronverwerving; controleer zo nodig de lokale ontvangstbewijzen',backup='NOT_RUN')
        try:r07e_restore_source_status()
        except Exception as e:reg_set(state='error',step='Bestaand R06 bewijs controleren',detail=str(e),backup='INCONCLUSIVE')
    detail_status()

def preflight():
    # The installed Update Manager calls only this entrypoint before binding Handler.
    asset_preflight();detail_init()

def prepare_server():
    preflight();return open_server()

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT),**kw)
    def end_headers(self):
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; worker-src 'self' blob:; object-src 'none'")
        self.send_header('Cache-Control','no-store');super().end_headers()
    def translate_path(self,path):
        if path=='/region.glb':return str(MESH_ROOT/'region.glb')
        if path in ('/radion_land_r07e.glb','/radion_buildings_r07e.glb'):return str(R07E_ROOT/path.lstrip('/'))
        if path.startswith('/vendor/'):return str(ASSET_ROOT/path.lstrip('/'))
        return super().translate_path(path)
    def do_GET(self):
        if self.path=='/detail/status':
            if self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}':self.reply(403,{'error':'Host geweigerd'});return
            try:self.reply(200,detail_status())
            except Exception as e:self.reply(500,{'revision':REVISION,'error':str(e)})
            return
        if self.path=='/health':
            self.reply(200,{'revision':REVISION,'code_sha256':code_hashes(),'port':self.server.server_port});return
        allowed={'/','/index.html','/style.css','/app.js','/radion_land_r07e.glb','/radion_buildings_r07e.glb'}|{'/vendor/'+k for k in VENDOR}
        if MESH_INFO is not None:allowed.add('/region.glb')
        if self.path not in allowed:self.send_error(404);return
        if self.path=='/':self.path='/index.html'
        super().do_GET()
    def reply(self,status,data):
        raw=json.dumps(data).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_POST(self):
        if self.path=='/detail/start':
            try:
                origin=f'http://127.0.0.1:{self.server.server_port}'
                need(self.headers.get('Host')==origin[7:] and self.headers.get('Origin')==origin,'Herkomst geweigerd')
                need(self.headers.get('Content-Type')=='application/json' and self.headers.get('Content-Length')=='2' and self.rfile.read(2)==b'{}','Geen parameters toegestaan')
                detail_start();self.reply(202,{'accepted':True})
            except Exception as e:self.reply(400,{'error':str(e)})
            return
        try:
            need(self.path in ('/evidence','/retry') and self.headers.get('Origin') in (f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}'),'Invalid origin');n=int(self.headers.get('Content-Length','0'));need(0<n<=20_000_000,'Invalid body length');data=json.loads(self.rfile.read(n));
            if self.path=='/retry':
                self.reply(200,{'file':data['file'],'backup':retry_feedback(data['file'])});return
            r=data['report'];need(r['schema']==1 and r['stage']=='CC6 Babylon native R07E' and r['backend'] in ('webgpu','webgl2'),'Invalid report');validate_feedback(r.get('feedback'));need(r.get('feedback') is None or (r.get('status')=='PASS' and data.get('screenshot')),'Feedback requires visible successful scene and screenshot');EVIDENCE.mkdir(exist_ok=True);need(shutil.disk_usage(EVIDENCE).free>=30_100_000_000,'Insufficient reserve')
            stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8];p=EVIDENCE/('CC6_BABYLON_R07E_'+('FEEDBACK_' if r.get('feedback') is not None else '')+r['backend']+'_'+stamp+'.json.gz');r['asset_sha256']={name:sha(R07E_ROOT/name) for name in R07E_FILES};need(all(r['asset_sha256'][name]==rec['sha256'] for name,rec in R07E_FILES.items()),'R07E asset identity changed');r['preview_archive_sha256']=R07E_ARCHIVE_SHA;need(r.get('world','pilot') in ('pilot','region'),'Invalid world');
            if r.get('world')=='region':
                need(MESH_INFO is not None and r.get('region_sha256')==MESH_INFO['sha256'] and reg_hash(MESH_ROOT/'region.glb')==MESH_INFO['sha256'],'Regional asset identity mismatch');r['asset_sha256']={'region':MESH_INFO['sha256']}
            r['vendor']=LOCK;r['code_sha256']=code_hashes();r['ui_revision']=REVISION;files=[]
            if data.get('screenshot'):
                s=data['screenshot'];need(s.startswith('data:image/png;base64,'),'Bad screenshot');raw=base64.b64decode(s.split(',',1)[1],validate=True);need(raw.startswith(b'\x89PNG\r\n\x1a\n'),'Bad PNG');png=p.with_name(p.name[:-8]+'.png');png.write_bytes(raw);r['screenshot_sha256']=sha(png);files.append(png)
            with gzip.open(p,'xt',encoding='utf-8') as f:json.dump(r,f,ensure_ascii=False,allow_nan=False)
            files.append(p);backup=backup_files(files)
            self.reply(200,{'file':p.name,'backup':backup})
        except Exception as e:self.reply(400,{'error':str(e)})

if __name__=='__main__':
    try:
        server,port=prepare_server()
        url=f'http://127.0.0.1:{port}/';print('CC6 Babylon R07E: '+url,flush=True)
        if shutil.which('termux-open-url'):subprocess.Popen(['termux-open-url',url])
        if server is not None:server.serve_forever()
    except Exception as e:
        print('HOLD:',e,file=sys.stderr,flush=True)
        try:
            EVIDENCE.mkdir(exist_ok=True);p=EVIDENCE/('CC6_BABYLON_R07E_PREFLIGHT_'+uuid.uuid4().hex[:8]+'.json.gz')
            with gzip.open(p,'xt',encoding='utf-8') as f:json.dump({'stage':'R03 local dependency/server preflight','status':'INCONCLUSIVE','version':VERSION,'error':str(e),'vendor':LOCK,'script_sha256':sha(__file__)},f)
            rc('copyto',str(p),'drive:CC6/evidence/'+p.name,'--immutable');print('Preflight evidence:',p,flush=True)
        except Exception as e2:print('Evidence backup failed:',e2,file=sys.stderr,flush=True)
        sys.exit(1)
