#!/usr/bin/env python3
"""One independent PDOK BGT extract; no change to R06 data or renderer."""
import argparse, datetime, fcntl, traceback, hashlib, json, os, pathlib, shutil, subprocess, sys, tempfile, time, urllib.parse, urllib.request, uuid, zipfile
BASE='https://api.pdok.nl/kadaster/bgt/download/v1_0'
BBOX=[113000,481000,120000,488000]
CAP=512*1024*1024
RESERVE=30_000_000_000
PAYLOAD={'featuretypes':['pand','waterdeel'],'format':'gmllight','geofilter':'POLYGON ((113000 481000,113000 488000,120000 488000,120000 481000,113000 481000))'}

def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def need(ok,msg):
    if not ok: raise ValueError(msg)
def hashes(path):
    s=hashlib.sha256(); m=hashlib.md5()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): s.update(b);m.update(b)
    return {'sha256':s.hexdigest(),'md5':m.hexdigest(),'bytes':path.stat().st_size}
def save(path,obj):
    with path.open('x') as f: json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False);f.flush()
def safe_url(href):
    u=urllib.parse.urljoin(BASE+'/',href); p=urllib.parse.urlparse(u)
    need(p.scheme=='https' and p.netloc=='api.pdok.nl' and p.path.startswith('/kadaster/bgt/download/v1_0/') and not p.fragment,'unexpected PDOK link: '+u)
    return u
def fetch(url,data=None):
    req=urllib.request.Request(safe_url(url),data=None if data is None else json.dumps(data).encode(),headers={'Accept':'application/json','Content-Type':'application/json','User-Agent':'CC6 BGT reference R07'})
    with urllib.request.urlopen(req,timeout=60) as r:
        safe_url(r.geturl()); b=r.read(8*1024*1024+1);need(len(b)<=8*1024*1024,'JSON too large');return json.loads(b)
def extract_url(status):
    need(status.get('status')=='COMPLETED','extract not completed')
    links=[]
    def walk(v):
        if isinstance(v,dict):
            for k,x in v.items():
                if k=='href' and isinstance(x,str) and urllib.parse.urlparse(x).path.endswith('/extract.zip'): links.append(safe_url(x))
                else:walk(x)
        elif isinstance(v,list):
            for x in v:walk(x)
    walk(status);need(len(set(links))==1,'missing or ambiguous extract link');u=links[0];need('/extract/' in urllib.parse.urlparse(u).path,'wrong extract path');return u
def zipcheck(path):
    with zipfile.ZipFile(path) as z:
        infos=z.infolist();need(0<len(infos)<=100,'ZIP entry count');need(sum(x.file_size for x in infos)<=2*1024**3,'ZIP expansion limit')
        for x in infos:
            p=pathlib.PurePosixPath(x.filename);need(not p.is_absolute() and '..' not in p.parts,'unsafe archive member')
        names=[x.filename for x in infos];need(any('pand' in x.lower() and x.lower().endswith(('.gml','.xml')) for x in names) and any('waterdeel' in x.lower() and x.lower().endswith(('.gml','.xml')) for x in names),'expected feature files absent')
        need(z.testzip() is None,'ZIP CRC error');return [{'name':x.filename,'uncompressed_bytes':x.file_size,'crc32':f'{x.CRC:08x}'} for x in infos]
def get_archive(url,root,path):
    need(shutil.disk_usage(root).free>=RESERVE+CAP,'free storage below reserve + cap')
    fd,name=tempfile.mkstemp(prefix='extract-',suffix='.partial',dir=root);os.close(fd);tmp=pathlib.Path(name); print('Onafhankelijk extract downloaden:',tmp.name,flush=True)
    try:
        req=urllib.request.Request(safe_url(url),headers={'User-Agent':'CC6 BGT reference R07','Accept':'application/zip'})
        with urllib.request.urlopen(req,timeout=60) as r,tmp.open('wb') as f:
            safe_url(r.geturl());length=r.headers.get('Content-Length');need(not length or int(length)<=CAP,'extract size cap');n=0;deadline=time.monotonic()+900
            for b in iter(lambda:r.read(1024*1024),b''):
                n+=len(b);need(n<=CAP and time.monotonic()<deadline,'extract size/time cap');f.write(b)
            need(not length or n==int(length),'incomplete extract')
        entries=zipcheck(tmp);need(not path.exists(),'destination conflict');tmp.rename(path);return entries
    except Exception:
        print('Diagnostische partial behouden:',tmp,flush=True);raise

def backup(path,remote):
    h=hashes(path);cmd=['rclone','copyto',str(path),remote,'--immutable','--checksum','--retries','1','--low-level-retries','2','--contimeout','30s','--timeout','120s'];subprocess.run(cmd,check=True,timeout=1200)
    out=subprocess.check_output(['rclone','md5sum',remote],text=True,timeout=180);need(out.split() and out.split()[0].lower()==h['md5'],'Drive MD5 readback mismatch');return h

def private_lock_path(root):
    # Android shared storage does not reliably implement flock. All writers of
    # this script use the same canonical root key in private Termux storage.
    lockdir=pathlib.Path.home()/'.cc6'/ 'locks'
    lockdir.mkdir(mode=0o700,parents=True,exist_ok=True)
    key=hashlib.sha256(os.fsencode(root.resolve())).hexdigest()
    return lockdir/('bgt-reference-'+key+'.lock')

def execute(root,ref):
    root.mkdir(parents=True,exist_ok=True)
    lockpath=private_lock_path(root)
    print('Preflight: private procesvergrendeling',flush=True)
    with lockpath.open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        print('Preflight: vergrendeling PASS; bestaande aanvraag controleren',flush=True)
        need(shutil.which('rclone') is not None,'rclone missing');need(shutil.disk_usage(root).free>=RESERVE,'storage reserve')
        state=root/'request.json';complete=root/'completed.json';archive=root/'extract.zip';receipt=root/'receipt.json'
        if state.exists():
            st=json.loads(state.read_text());need(st['payload']==PAYLOAD and st['bbox_rd']==BBOX,'request state scope mismatch');print('Bestaande aanvraag hervatten',flush=True)
        else:
            need(not any(x.exists() for x in (complete,archive,receipt)),'inconsistent state');need(shutil.disk_usage(root).free>=RESERVE+CAP,'free storage below reserve + cap')
            # Persist intent before POST; if response is lost, never blindly submit a duplicate.
            intent=root/'post_intent.json';need(not intent.exists(),'previous POST unresolved; review intent before another request')
            specpath=root/'openapi.json';spec=json.loads(specpath.read_text()) if specpath.exists() else fetch(BASE+'/openapi.json')
            need('post' in spec['paths']['/full/custom'] and 'get' in spec['paths']['/full/custom/{downloadRequestId}/status'],'API contract changed')
            if not specpath.exists():save(specpath,spec)
            save(intent,{'timestamp':now(),'payload':PAYLOAD})
            response=fetch(BASE+'/full/custom',PAYLOAD);rid=str(uuid.UUID(response['downloadRequestId']));st={'schema':1,'created_utc':now(),'payload':PAYLOAD,'bbox_rd':BBOX,'download_request_id':rid,'response':response,'openapi_sha256':hashes(root/'openapi.json')['sha256']};save(state,st)
        rid=str(uuid.UUID(st['download_request_id']));deadline=time.monotonic()+600
        if complete.exists(): status=json.loads(complete.read_text())
        else:
            while True:
                status=fetch(BASE+'/full/custom/'+rid+'/status');print('PDOK status:',status.get('status'),flush=True)
                if status.get('status')=='COMPLETED':save(complete,status);break
                need(status.get('status') not in ('FAILED','ERROR','CANCELLED','EXPIRED'),'PDOK request failed: '+str(status));need(time.monotonic()<deadline,'PDOK waiting limit; rerun resumes same request');time.sleep(10)
        url=extract_url(status)
        if archive.exists(): entries=zipcheck(archive)
        else: entries=get_archive(url,root,archive)
        h=hashes(archive)
        if receipt.exists(): old=json.loads(receipt.read_text());need(old['archive']==h,'existing extract identity conflict')
        else:save(receipt,{'schema':1,'stage':'independent-reference-acquisition-r07','request':st,'status_response':status,'extract_url':url,'archive':h,'members':entries,'received_utc':now(),'repo_ref':ref,'script_sha256':hashes(pathlib.Path(__file__))['sha256'],'source_coverage':'INCONCLUSIVE','scope':'independent delivery interface; snapshot and ID comparison not yet performed'})
        remote='drive:CC6/backup/derived/geodata/R07_BGT_REFERENCE/'+rid+'/'
        print('Drive archief en ontvangstbewijs verifiëren',flush=True)
        for path in (archive,receipt,root/'openapi.json',state,complete): backup(path,remote+path.name)
        stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8];proof=root/('CC6_BGT_REFERENCE_R07_'+stamp+'.json');save(proof,{'status':'PASS','source_coverage':'INCONCLUSIVE','backup':'PASS','archive_remote':remote+archive.name,'receipt_remote':remote+receipt.name,'archive':h,'repo_ref':ref,'script_sha256':hashes(pathlib.Path(__file__))['sha256'],'timestamp':now()});backup(proof,'drive:CC6/evidence/'+proof.name)
        print('PASS onafhankelijke extractverwerving; ID vergelijking nog nodig. Bewijs:',proof.name,flush=True)

def selftest():
    good={'status':'COMPLETED','_links':{'download':{'href':'/kadaster/bgt/download/v1_0/extract/123/extract.zip'}}}
    need(extract_url(good)==BASE+'/extract/123/extract.zip','valid link');n=1
    for bad in ({'status':'PENDING'}, {'status':'COMPLETED','href':'https://example.com/extract.zip'},{'status':'COMPLETED','href':'/kadaster/bgt/download/v1_0/no/extract.zip'},{'status':'COMPLETED','links':[good['_links']['download'],{'href':BASE+'/extract/456/extract.zip'}]}):
        try:extract_url(bad)
        except ValueError:n+=1
        else:raise AssertionError('bad link accepted')
    with tempfile.TemporaryDirectory() as d:
        p=pathlib.Path(d)/'good.zip'
        with zipfile.ZipFile(p,'w') as z:z.writestr('bgt_pand.gml','<x/>');z.writestr('bgt_waterdeel.gml','<x/>')
        need(len(zipcheck(p))==2,'good zip');n+=1
        p=pathlib.Path(d)/'bad.zip'
        with zipfile.ZipFile(p,'w') as z:z.writestr('../bgt_pand.gml','x');z.writestr('bgt_waterdeel.gml','x')
        try:zipcheck(p)
        except ValueError:n+=1
        else:raise AssertionError('unsafe zip accepted')
    print(f'{n}/{n} helper fixtures PASS; HTTP/Drive/native NOT_RUN')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=pathlib.Path,default=pathlib.Path('/storage/emulated/0/Documents/CC6/derived/geodata/R07_BGT_REFERENCE'));p.add_argument('--repo-ref',default='unknown');p.add_argument('--self-test',action='store_true');a=p.parse_args()
    if a.self_test:selftest();return
    print('CC6 R07: eenmalig onafhankelijk BGT referentie-extract; geen R06 herdownload.',flush=True)
    try:execute(a.root,a.repo_ref)
    except Exception as e:
        print('INCONCLUSIVE:',type(e).__name__,str(e),flush=True)
        trace=traceback.format_exc();print(trace,flush=True)
        try:
            stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8];a.root.mkdir(parents=True,exist_ok=True);p=a.root/('CC6_BGT_REFERENCE_R07_ERROR_'+stamp+'.json');save(p,{'status':'INCONCLUSIVE','source_coverage':'INCONCLUSIVE','error':str(e),'error_type':type(e).__name__,'errno':getattr(e,'errno',None),'traceback':trace,'script_sha256':hashes(pathlib.Path(__file__))['sha256'],'repo_ref':a.repo_ref,'timestamp':now()});backup(p,'drive:CC6/evidence/'+p.name)
        except Exception as u:print('Bewijsupload niet bevestigd:',str(u),flush=True)
        sys.exit(1)
if __name__=='__main__':main()
