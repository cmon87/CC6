#!/usr/bin/env python3
"""Bounded regional batch production from pinned R04/R06/R07F inputs; no acquisition or model generation."""
import argparse, concurrent.futures, gzip, hashlib, json, os, pathlib as P, shutil, subprocess, sys, time
BASE='0ce680de7848a8e973957811625960f62bd208dc'
INDEX='7aa738ebb1d0d5eceec6ac4c8e057d345ddc0b5031085adcdbc02289b28a498f'
R04='60b3f9896ae1373a247381fb7ebbb46306aed04f32f4b00d64ce5d9b0eb29723'
R06='4fdc9bade1d02b5aa33fce828301e9957d2316fa4c57802f9c3764f799eab2c4'
WORKER='0e1adb83064f9e84f18219559d0d93d888a3be90bda433fae5061a08f6c078d2'
REGION=(113000,481000,120000,488000)
CENTRAL=(116200,483800,117400,485000)
KINDS=('DTM','RGB','pand','waterdeel')
RESERVE=30_000_000_000

def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(p):
    with P.Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def readgz(p):
    with gzip.open(p,'rt') as f:return json.load(f)
def write(p,x):
    tmp=p.with_name(p.name+'.tmp');tmp.write_text(json.dumps(x,indent=2,allow_nan=False)+'\n');os.replace(tmp,p)
def overlap(a,b):return max(a[0],b[0])<min(a[2],b[2]) and max(a[1],b[1])<min(a[3],b[3])
def source_manifest(root,tiles,r06):
    d={'r06_report':str(r06.resolve()),'tiles':{}}
    for t in tiles:
        q=d['tiles'][t]={}
        for k in KINDS:
            base=root/'derived/geodata'/('R04_BASE' if k in ('DTM','RGB') else 'R06_SOURCES')/t/k
            q[k]={'path':str(base/(k+'.tif')),'receipt':str(base/'receipt.json')} if k in ('DTM','RGB') else str(base/(k+'.json.gz'))
    return d

def verify_tiles(m,tiles,rows):
    good={};errors={}
    for t in sorted(tiles):
        try:
            q=m['tiles'][t];r={}
            for k in KINDS:
                rec=rows[t,k];v=q[k];p=P.Path(v['path'] if isinstance(v,dict) else v)
                need(p.is_file() and p.stat().st_size==rec['bytes'] and sha(p)==rec['sha256'],f'{t} {k} source mismatch')
                if isinstance(v,dict):
                    receipt=P.Path(v['receipt']);need(json.loads(receipt.read_text())==rec,f'{t} {k} receipt differs from pinned R04 report')
                    r[k]={'sha256':rec['sha256'],'receipt_sha256':sha(receipt)}
                else:r[k]={'sha256':rec['sha256']}
            good[t]=r
        except (OSError,ValueError,KeyError) as e:errors[t]=str(e)
    return good,errors

def group_report(path,job,expected):
    r=json.loads((path/'report.json').read_text());need(r['status']=='PASS' and r['bbox_rd']==job['bbox_rd'] and r['script_sha256']==WORKER,'group receipt mismatch');need(r['inputs']==expected,'group source identity mismatch')
    need(all(sha(path/k)==h for k,h in r['outputs'].items()),'group output hash mismatch');return r

def main():
    p=argparse.ArgumentParser();p.add_argument('--index',type=P.Path,required=True);p.add_argument('--r04-report',type=P.Path,required=True);p.add_argument('--r06-report',type=P.Path,required=True);p.add_argument('--out',type=P.Path,required=True);p.add_argument('--reuse',type=P.Path);p.add_argument('--bbox',type=int,nargs=4,default=CENTRAL);p.add_argument('--workers',type=int,choices=(1,2),default=1);g=p.add_mutually_exclusive_group(required=True);g.add_argument('--manifest',type=P.Path);g.add_argument('--asset-root',type=P.Path);a=p.parse_args()
    print('CC6 R07H: regionale verwerking, uitsluitend bestaande bronnen',flush=True)
    worker=P.Path(__file__).with_name('group_worker_r07g.py');need(sha(worker)==WORKER,'worker identity');need(sha(a.index)==INDEX and sha(a.r04_report)==R04 and sha(a.r06_report)==R06,'pinned input identity')
    index=readgz(a.index);b=tuple(a.bbox);need(index['bbox_rd']==list(REGION) and REGION[0]<=b[0]<b[2]<=REGION[2] and REGION[1]<=b[1]<b[3]<=REGION[3],'bounds outside region')
    selected=[k for k in index['priority_radion_distance_only'] if overlap(index['jobs'][k]['bbox_rd'],b)]
    tiles=set(t for k in selected for t in index['jobs'][k]['contexts']['150']['source_tiles']);need(selected,'empty selection')
    rows={(r['tile'],r['kind']):r for pp in (a.r04_report,a.r06_report) for r in readgz(pp)['layers']}
    m=json.loads(a.manifest.read_text()) if a.manifest else source_manifest(a.asset_root.resolve(),tiles,a.r06_report)
    m['r06_report']=str(a.r06_report.resolve());good,bad=verify_tiles(m,tiles,rows)
    a.out.mkdir(parents=True,exist_ok=True);groups=a.out/'groups';groups.mkdir(exist_ok=True);logs=a.out/'logs';logs.mkdir(exist_ok=True)
    need(shutil.disk_usage(a.out).free>=RESERVE+len(selected)*32_000_000,'storage reserve + bounded output estimate');write(a.out/'manifest.json',m)
    result={'base_ref':BASE,'stage':'R07H','script_sha256':sha(__file__),'index_sha256':INDEX,'r04_sha256':R04,'r06_sha256':R06,'worker_sha256':WORKER,'bbox_rd':list(b),'source_tiles_verified':sorted(good),'source_tiles_unavailable':bad,'selected':selected,'workers':a.workers,'groups':{},'native':'NOT_RUN','coarse_fine_transition':'NOT_RUN','regional_acceptance':'NOT_RUN'}
    def run(k):
        j=index['jobs'][k];ctx=j['contexts']['150'];ts=ctx['source_tiles'];start=time.monotonic();dst=groups/k
        if not ctx['inside_region']:return {'status':'INCONCLUSIVE','reason':'outer context policy open'}
        if any(t not in good for t in ts):return {'status':'ENV_BLOCKED','reason':'missing or invalid required local source','tiles':[t for t in ts if t not in good]}
        expected={t:good[t] for t in ts}
        try:
            if dst.exists():r=group_report(dst,j,expected);mode='resume'
            elif a.reuse and (a.reuse/k).is_dir():
                prior=a.reuse/k;r=group_report(prior,j,expected);shutil.copytree(prior,dst);group_report(dst,j,expected);mode='reuse'
            else:
                need(shutil.disk_usage(a.out).free>=RESERVE+32_000_000,'storage reserve');log=logs/(k+'.'+str(time.time_ns())+'.log')
                env={**os.environ,'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1'}
                with log.open('x') as f:
                    cp=subprocess.run([sys.executable,'-u',str(worker),str(a.out/'manifest.json'),str(dst),'--bbox',*map(str,j['bbox_rd'])],stdout=f,stderr=subprocess.STDOUT,env=env,timeout=180)
                if cp.returncode:return {'status':'INCONCLUSIVE','reason':'worker rejected group; inspect log','log':str(log),'returncode':cp.returncode,'seconds':round(time.monotonic()-start,3)}
                r=group_report(dst,j,expected);mode='produced'
            return {'status':'PASS','mode':mode,'report_sha256':sha(dst/'report.json'),'faces':sum(q['faces'] for q in r['mesh'].values()),'max_rss_mib':r['max_rss_mib'],'seconds':round(time.monotonic()-start,3)}
        except (OSError,ValueError,KeyError,subprocess.TimeoutExpired) as e:return {'status':'INCONCLUSIVE','reason':str(e),'seconds':round(time.monotonic()-start,3)}
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as pool:
        jobs={pool.submit(run,k):k for k in selected}
        for n,f in enumerate(concurrent.futures.as_completed(jobs),1):
            k=jobs[f];r=f.result();result['groups'][k]=r;write(a.out/'batch_report.json',result);print(f'{n}/{len(selected)} {k} {r["status"]} {r.get("mode",r.get("reason",""))}',flush=True)
    result['counts']={s:sum(r['status']==s for r in result['groups'].values()) for s in ('PASS','INCONCLUSIVE','ENV_BLOCKED')};result['status']='PASS' if result['counts']['PASS']==len(selected) else 'INCONCLUSIVE';write(a.out/'batch_report.json',result);print('END',result['status'],result['counts'],'report',a.out/'batch_report.json',flush=True);return 0 if result['status']=='PASS' else 2
if __name__=='__main__':sys.exit(main())
