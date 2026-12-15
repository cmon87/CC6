#!/usr/bin/env python3
"""Targeted BGT polygon ingest for the existing CC6 RADION pilot, no AHN requests."""
import argparse, datetime, gzip, hashlib, json, math, pathlib, shutil, subprocess, sys, urllib.parse as u, urllib.request as q, uuid

BASE='https://api.pdok.nl/kadaster/bgt/ogc/v1/collections/'
RD='http://www.opengis.net/def/crs/EPSG/0/28992'
LAYERS=('waterdeel','pand')
LIMIT=500

def need(ok,msg):
    if not ok: raise ValueError(msg)

def canonical(x): return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def sha(b): return hashlib.sha256(b).hexdigest()

def polygon(f,bbox):
    g=f.get('geometry') or {}; c=g.get('coordinates');typ=g.get('type')
    need(typ in ('Polygon','MultiPolygon') and isinstance(c,list) and c,'Expected polygon geometry')
    pts=[]
    for p in ([c] if typ=='Polygon' else c):
        need(isinstance(p,list) and p,'Empty polygon')
        for ring in p:
            need(isinstance(ring,list) and len(ring)>=4 and ring[0]==ring[-1],'Open/short ring')
            for v in ring:
                need(isinstance(v,list) and len(v)>=2 and all(type(n) in (float,int) and math.isfinite(n) for n in v[:2]),'Invalid coordinate')
                x,y=v[:2];need(0<=x<=300000 and 280000<=y<=630000,'Not plausible RD');pts.append((x,y))
    xs,ys=zip(*pts); x,y,X,Y=bbox
    need(max(xs)>=x and min(xs)<=X and max(ys)>=y and min(ys)<=Y,'Feature bbox outside request')

def active(f):
    p=f.get('properties') or {};keys=('eind_registratie','termination_date','status','plus_status')
    need(all(k in p for k in keys),'Current-status field missing')
    return p['eind_registratie'] is None and p['termination_date'] is None and p['status']=='bestaand' and p['plus_status'] in (None,'bestaand')

def request(url,expected_path):
    p=u.urlparse(url);need((p.scheme,p.netloc,p.path)==('https','api.pdok.nl',expected_path),'Unexpected continuation URL')
    req=q.Request(url,headers={'User-Agent':'CC6-pilot-bgt-r01/1','Accept':'application/geo+json, application/json'})
    with q.urlopen(req,timeout=40) as r:
        end=u.urlparse(r.geturl());need((end.scheme,end.netloc,end.path)==(p.scheme,p.netloc,p.path),'Unexpected redirect')
        raw=r.read(8*1024*1024+1);need(len(raw)<=8*1024*1024,'Page byte limit')
    return json.loads(raw),len(raw)

def collect(layer,bbox,get=request):
    endpoint=BASE+layer+'/items';path=u.urlparse(endpoint).path
    url=endpoint+'?'+u.urlencode({'f':'json','limit':LIMIT,'bbox':','.join(map(str,bbox)),'bbox-crs':RD,'crs':RD})
    rows=[];pages=[];seen=set();fingerprints=set();matched=set();total=0
    while url:
        need(url not in seen and len(pages)<64,'Pagination cycle or limit');seen.add(url)
        d,n=get(url,path);total+=n;need(total<=32*1024*1024,'Layer byte limit')
        fs=d.get('features');need(d.get('type')=='FeatureCollection' and isinstance(fs,list) and len(fs)<=LIMIT,'Invalid FeatureCollection')
        need('numberReturned' not in d or str(d['numberReturned'])==str(len(fs)),'numberReturned mismatch')
        for f in fs:
            polygon(f,bbox); h=sha(canonical(f).encode());need(h not in fingerprints,'Duplicate record');fingerprints.add(h);rows.append(f)
        m=d.get('numberMatched')
        if type(m) is int and m>=0 or isinstance(m,str) and m.isdigit():matched.add(int(m))
        nxt=[x['href'] for x in d.get('links',[]) if x.get('rel')=='next' and isinstance(x.get('href'),str)]
        need(len(nxt)<=1 and (fs or not nxt),'Ambiguous pagination')
        pages.append({'url':url,'returned':len(fs),'number_matched':m,'response_bytes':n,'features_sha256':sha(canonical(fs).encode())})
        url=u.urljoin(url,nxt[0]) if nxt else None
        print(layer,'page',len(pages),'records',len(rows),flush=True)
    need(len(matched)<=1 and (not matched or len(rows)==next(iter(matched))),'Source count mismatch')
    current=[f for f in rows if active(f)]; ids=[(f.get('properties') or {}).get('lokaal_id') for f in current]
    need(all(isinstance(x,str) and x for x in ids) and len(set(ids))==len(ids),'Current ID missing/duplicate')
    return {'schema':1,'layer':layer,'bbox_rd':bbox,'requested_crs':'EPSG:28992','source':endpoint,'features':rows,'active_ids':ids,'pages':pages,'count':len(rows),'current':len(current),'source_total':next(iter(matched)) if matched else None,'coverage':'PASS' if matched else 'INCONCLUSIVE','geometry_check':'ring structure and RD plausibility; topology/CRS metadata not independently validated'}

def rc(*args):
    p=subprocess.run(['rclone',*args,'--contimeout','15s','--timeout','60s','--retries','1'],capture_output=True,timeout=180)
    need(p.returncode==0,p.stderr.decode(errors='replace')[-1000:]);return p.stdout

def backup(path,remote):
    b=path.read_bytes();rc('copyto',str(path),remote,'--immutable');m=json.loads(rc('lsjson',remote,'--stat','--hash'))
    md={k.lower():v for k,v in m.get('Hashes',{}).items()}.get('md5')
    need(m['Size']==len(b) and md==hashlib.md5(b).hexdigest(),'Drive verification failed')
    return {'path':remote,'sha256':sha(b),'bytes':len(b)}

def selftest():
    box=[116487,484087,116987,484587];ring=[[116500,484100],[116510,484100],[116510,484110],[116500,484100]]
    f={'type':'Feature','geometry':{'type':'Polygon','coordinates':[ring]},'properties':{'lokaal_id':'x','eind_registratie':None,'termination_date':None,'status':'bestaand','plus_status':None}}
    assert active(f);polygon(f,box)
    d={'type':'FeatureCollection','features':[f],'numberReturned':1,'numberMatched':1,'links':[]}
    assert collect('pand',box,lambda *_:(d,1))['coverage']=='PASS'
    for bad in [dict(d,numberReturned=2),dict(d,numberMatched=2),dict(d,features=[f,f],numberReturned=2,numberMatched=2)]:
        try:collect('pand',box,lambda *_:(bad,1))
        except ValueError:pass
        else:raise AssertionError('Invalid data accepted')
    print('Fixture checks PASS',flush=True)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--repo',type=pathlib.Path);ap.add_argument('--ref');ap.add_argument('--selftest',action='store_true');a=ap.parse_args();selftest()
    if a.selftest:return 0
    need(a.repo and a.ref and len(a.ref)==40,'Pinned repo/ref required')
    cfg=json.loads(subprocess.check_output(['git','-C',str(a.repo),'show',a.ref+':config/region_r01.json'],timeout=20));root=pathlib.Path(cfg['asset_root']);box=cfg['pilot_bbox']
    need(root.is_dir() and shutil.which('rclone') and shutil.disk_usage(root).free>=cfg['reserve_bytes']+128*1024*1024,'Preflight: root/rclone/reserve')
    print('CC6 pilot BGT: water and building footprints only',flush=True)
    dst=root/'geodata'/'vector_sources'/'bgt'/'pilot_r01'/a.ref[:12];dst.mkdir(parents=True,exist_ok=True)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8]
    report={'schema':1,'stage':'pilot-bgt-r01','git_ref':a.ref,'script_sha256':sha(pathlib.Path(__file__).read_bytes()),'bbox_rd':box,'layers':{},'errors':[]}
    for layer in LAYERS:
        p=dst/(layer+'.json.gz');rec={};report['layers'][layer]=rec
        try:
            if p.exists():
                doc=json.loads(gzip.decompress(p.read_bytes()));need(doc['bbox_rd']==box and doc['layer']==layer and doc['script_sha256']==report['script_sha256'],'Existing file conflict');need(doc['features_sha256']==sha(canonical(doc['features']).encode()),'Existing file content hash mismatch');rec['reused']=True
            else:
                doc=collect(layer,box);doc['script_sha256']=report['script_sha256'];doc['features_sha256']=sha(canonical(doc['features']).encode());raw=gzip.compress(canonical(doc).encode(),mtime=0)
                with p.open('xb') as f:f.write(raw)
                rec['reused']=False
            rec.update(count=doc['count'],current=doc['current'],coverage=doc['coverage'],backup=backup(p,'drive:CC6/backup/'+str(p.relative_to(root))),status='PASS')
        except Exception as e:rec['status']='INCONCLUSIVE';report['errors'].append(layer+': '+str(e));print('HOLD',layer,e,flush=True)
    report['status']='INCONCLUSIVE' if report['errors'] or any(x.get('coverage')!='PASS' for x in report['layers'].values()) else 'PASS'
    report['free_bytes']=shutil.disk_usage(root).free
    evidence=root/'evidence'/('CC6_PILOT_BGT_R01_'+stamp+'.json.gz');evidence.parent.mkdir(exist_ok=True)
    with evidence.open('xb') as f:f.write(gzip.compress(canonical(report).encode(),mtime=0))
    backup(evidence,'drive:CC6/evidence/'+evidence.name);print('Report',evidence,report['status'],flush=True)
    return 1 if report['errors'] else 0

if __name__=='__main__':
    try:sys.exit(main())
    except Exception as e:print('HOLD',e,file=sys.stderr,flush=True);sys.exit(1)
