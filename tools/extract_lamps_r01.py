#!/usr/bin/env python3
"""CC6 lamp extraction R01: spatial partitions, no offset paging or silent ID dedup."""
import collections, datetime, fcntl, gzip, hashlib, json, math, os, pathlib, shutil, subprocess, sys, tempfile, time, urllib.parse, urllib.request, uuid, xml.etree.ElementTree as ET

ROOT=pathlib.Path("/storage/emulated/0/Documents/CC6")
BOX=(113000,481000,120000,488000)
URL="https://api.data.amsterdam.nl/v1/wfs/leidingeninfrastructuur"
LAYER="app:amsterdam_ovl_lichtpunten"
RD="urn:ogc:def:crs:EPSG::28992"
LIMIT=500
CACHE=ROOT/"cache"/"lamp_extract_r01"
MAX_AGE=7200
RESERVE=30_000_000_000

def canonical(x):
    return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)
def fingerprint(f):
    return hashlib.sha256(canonical(f).encode()).hexdigest()
def point(f):
    g=f.get("geometry") or {}; c=g.get("coordinates")
    if g.get("type")!="Point" or not isinstance(c,list) or len(c)<2:
        raise ValueError("Geen puntgeometrie")
    x,y=c[:2]
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in (x,y)):
        raise ValueError("Ongeldige RD-coordinaten")
    return x,y
def inside(f,b):
    x,y=point(f)
    return b[0]<=x<=b[2] and b[1]<=y<=b[3]
def owns(f,b):
    x,y=point(f)
    return inside(f,b) and (x<b[2] or b[2]==BOX[2]) and (y<b[3] or b[3]==BOX[3])
def split(b):
    x,y,X,Y=b
    if X-x>=Y-y:
        m=(x+X)//2
        if not x<m<X: raise ValueError("Deelgebied niet verder deelbaar")
        return [(x,y,m,Y),(m,y,X,Y)]
    m=(y+Y)//2
    if not y<m<Y: raise ValueError("Deelgebied niet verder deelbaar")
    return [(x,y,X,m),(x,m,X,Y)]
def merge(leaves,total):
    # Half-open ownership avoids discarding distinct co-located points or same-ID rows.
    rows=[]; excluded=[]; owner_counts=collections.Counter()
    for b,fs in leaves:
        skip=collections.Counter()
        for f in fs:
            if not inside(f,b):raise ValueError("Punt buiten opgevraagd deelgebied: "+str(b))
            key=fingerprint(f)
            if owns(f,b):
                rows.append(f);owner_counts[key]+=1
            else:skip[key]+=1
        excluded.append(skip)
    for skip in excluded:
        if any(owner_counts[k]<n for k,n in skip.items()):
            raise ValueError("Grensobject mist identieke rij in eigenaar-deelgebied")
    if len(rows)!=total:
        raise ValueError(f"Regionaal aantal wijkt af: {len(rows)} versus {total}")
    return rows,{"raw_rows":sum(len(fs) for _,fs in leaves),"boundary_rows_excluded":sum(sum(s.values()) for s in excluded),"owned_rows":len(rows)}
def ids(rows,key):
    vals=collections.defaultdict(list);missing=0
    for f in rows:
        v=f.get("id") if key=="feature.id" else (f.get("properties") or {}).get("id")
        if v is None or v=="" or type(v) not in (str,int):
            missing+=1;continue
        vals[canonical(v)].append(f)
    dup={k:fs for k,fs in vals.items() if len(fs)>1}
    return {"missing":missing,"unique_values":len(vals),"duplicate_groups":len(dup),"rows_with_duplicate_id":sum(map(len,dup.values())),
            "examples":[{"id":json.loads(k),"rows":len(fs),"distinct_records":len({fingerprint(f) for f in fs}),"positions":[point(f) for f in fs[:4]]} for k,fs in list(dup.items())[:20]]}
def identity(rows):
    a=ids(rows,"feature.id");b=ids(rows,"properties.id")
    chosen=next((k for k,d in (("feature.id",a),("properties.id",b)) if not d["missing"] and not d["duplicate_groups"]),None)
    return {"status":"PASS" if chosen else "INCONCLUSIVE","chosen_key":chosen,"feature.id":a,"properties.id":b,"exact_duplicate_records":len(rows)-len({fingerprint(f) for f in rows})}

def selftest():
    def f(x,y,i,provider=None):
        d={"type":"Feature","geometry":{"type":"Point","coordinates":[x,y]},"properties":{"id":i}}
        if provider is not None:d["id"]=provider
        return d
    left,right=split(BOX)
    a=f(114000,482000,7,"lamp.a");b=f(left[2],482000,7,"lamp.b");c=f(119000,483000,8,"lamp.c")
    rows,stats=merge([(left,[a,b]),(right,[b,c])],3)
    assert len(rows)==3 and stats["boundary_rows_excluded"]==1
    diag=identity(rows)
    assert diag["chosen_key"]=="feature.id" and diag["properties.id"]["duplicate_groups"]==1
    # Same ID, different position: preserve both, report unresolved identity.
    d=f(114000,482000,9);e=f(114010,482000,9)
    rows,_=merge([(left,[d,e]),(right,[])],2)
    assert identity(rows)["status"]=="INCONCLUSIVE" and len(rows)==2
    # Distinct lights at same position are not collapsed.
    q=f(114000,482000,10);rows,_=merge([(left,[d,q]),(right,[])],2);assert len(rows)==2
    # Exact same-row duplicate is not silently discarded within the owner partition.
    rows,_=merge([(left,[d,d]),(right,[])],2);assert identity(rows)["exact_duplicate_records"]==1
    for leaves,n in [([(left,[a,b]),(right,[c])],2), ([(left,[a]),(right,[c])],3), ([(left,[c]),(right,[])],1)]:
        try:merge(leaves,n)
        except ValueError:pass
        else:raise AssertionError("Onjuiste merge geaccepteerd")
    print("Zelftest PASS: grensobjecten, ID-conflicten, co-locatie, exacte duplicaten, ontbrekende rijen en bbox.",flush=True)

def request(b,**extra):
    args={"SERVICE":"WFS","VERSION":"2.0.0","REQUEST":"GetFeature","TYPENAMES":LAYER,
          "BBOX":",".join(map(str,b))+","+RD,"SRSNAME":RD,**extra}
    url=URL+"?"+urllib.parse.urlencode(args)
    for i in range(3):
        try:
            q=urllib.request.Request(url,headers={"User-Agent":"CC6-lamps-r01/1.0","Accept":"application/json, application/xml, */*"})
            with urllib.request.urlopen(q,timeout=60) as r:
                if urllib.parse.urlparse(r.geturl()).scheme!="https":raise ValueError("Onveilige redirect")
                data=r.read(16*1024*1024+1)
                if len(data)>16*1024*1024:raise ValueError("Responslimiet")
                return data
        except (OSError,ValueError):
            if i==2:raise
            time.sleep(2*(i+1))
def hits(b):
    xml=ET.fromstring(request(b,RESULTTYPE="hits"))
    n=xml.attrib.get("numberMatched","")
    if xml.tag.split("}")[-1]!="FeatureCollection" or not n.isdigit():
        raise ValueError("Geen controleerbaar WFS hits-aantal")
    return int(n)
def validate(fs,b,n):
    if not isinstance(fs,list) or len(fs)!=n:raise ValueError(f"Deelgebied-aantal wijkt af: {b}, verwacht {n}, ontvangen {len(fs) if isinstance(fs,list) else 'ongeldig'}")
    for f in fs:
        if not isinstance(f,dict) or not inside(f,b):raise ValueError("Ongeldig feature of RD-bbox "+str(b))
        fingerprint(f)
    return fs
def atomic_gzip(p,d):
    p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".cc6-part-",dir=p.parent);os.close(fd)
    try:
        with gzip.open(tmp,"wt",encoding="utf-8") as o:json.dump(d,o,ensure_ascii=False,separators=(",",":"))
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def fetch_leaf(b,n):
    p=CACHE/("_".join(map(str,b))+".json.gz")
    # Resume only recent validated leaves; their current hit counts are checked by caller.
    if p.is_file():
        try:
            with gzip.open(p,"rt",encoding="utf-8") as f:d=json.load(f)
            if d.get("schema")==1 and d.get("layer")==LAYER and d.get("url")==URL and d.get("bbox")==list(b) and d.get("hits")==n and 0<=time.time()-d.get("time",0)<=MAX_AGE:
                fs=validate(d.get("features"),b,n)
                if hashlib.sha256(canonical(fs).encode()).hexdigest()==d.get("sha256"):
                    return fs,True
        except (ValueError,OSError,TypeError):pass
    if n==0:fs=[]
    else:
        d=json.loads(request(b,COUNT=LIMIT,OUTPUTFORMAT="geojson"))
        if d.get("type")!="FeatureCollection":raise ValueError("Geen GeoJSON FeatureCollection")
        fs=validate(d.get("features"),b,n)
        if "numberReturned" in d and str(d["numberReturned"])!=str(n):raise ValueError("numberReturned wijkt af")
        if hits(b)!=n:raise ValueError("Deelgebied-totaal veranderde tijdens ophalen")
    atomic_gzip(p,{"schema":1,"layer":LAYER,"url":URL,"bbox":list(b),"hits":n,"time":time.time(),"features":fs,"sha256":hashlib.sha256(canonical(fs).encode()).hexdigest()})
    return fs,False
def collect(b,n,leaves,report,depth=0):
    if depth>20 or len(report["partitions"])>=2048:raise ValueError("Ruimtelijke opdeling overschrijdt veiligheidslimiet")
    if n>LIMIT:
        for c in split(b):collect(c,hits(c),leaves,report,depth+1)
    else:
        fs,reused=fetch_leaf(b,n)
        leaves.append((b,fs));report["partitions"].append({"bbox":b,"hits":n,"returned":len(fs),"reused":reused})
        print("Deelgebied",b,":",n,"lichtpunten","(cache)" if reused else "",flush=True)
def rc(*a):
    p=subprocess.run(["rclone",*a,"--contimeout","15s","--timeout","60s","--retries","1"],capture_output=True,timeout=240)
    if p.returncode:raise RuntimeError(p.stderr.decode(errors="replace")[-2000:])
    return p.stdout
def backup(p,rel):
    raw=p.read_bytes();md5=hashlib.md5(raw).hexdigest();sha=hashlib.sha256(raw).hexdigest()
    remote="drive:CC6/"+rel;rc("copyto",str(p),remote,"--immutable")
    item=json.loads(rc("lsjson",remote,"--stat","--hash"))
    md=next((v for k,v in (item.get("Hashes") or {}).items() if k.lower()=="md5"),None)
    if item.get("Size")!=len(raw) or md!=md5:raise ValueError("Drive-back-up niet bevestigd")
    return {"path":str(p.relative_to(ROOT)),"bytes":len(raw),"sha256":sha,"md5":md5,"backup":remote}
def main():
    selftest()
    if not ROOT.is_dir() or not shutil.which("rclone"):raise RuntimeError("CC6-map of rclone ontbreekt")
    lock=(pathlib.Path.home()/".cc6-migration.lock").open("a");fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"_"+uuid.uuid4().hex[:8]
    r={"schema":1,"stage":"lamp-extract-r01","utc":stamp,"bbox_rd":BOX,"source":URL,"layer":LAYER,"prior_report":"CC6_SOURCE_AUDIT_R00_20261215T143814Z_9f99fc5c.json.gz","prior_hits":5291,"partitions":[],"status":"INCONCLUSIVE","coverage_status":"NOT_RUN","identity":{"status":"NOT_RUN"},"errors":[],"snapshot_limit":"WFS biedt hier geen bevestigde snapshot: tellingen en grenscontrole bewijzen geen onveranderlijkheid tijdens extractie. Cache max 2 uur; alleen recente gevalideerde bladeren met gelijk actueel aantal hergebruikt."}
    try:
        if shutil.disk_usage(ROOT).free<RESERVE+128*1024*1024:raise RuntimeError("Opslagreserve")
        n=hits(BOX);r["hits_before"]=n
        if not 0<n<=100000:raise ValueError("Onverwacht regionaal lichtpunt-aantal")
        leaves=[];collect(BOX,n,leaves,r)
        r["hits_after"]=hits(BOX)
        if r["hits_after"]!=n:raise ValueError("Regionale telling wijzigde tijdens ophalen")
        rows,stats=merge(leaves,n);r.update(stats);r["coverage_status"]="PASS";r["identity"]=identity(rows)
        r["mastcode"]=dict(collections.Counter(str((f.get("properties") or {}).get("mastcode") or "(onbekend)") for f in rows))
        r["bouwtype"]=dict(collections.Counter(str((f.get("properties") or {}).get("bouwtype") or "(onbekend)") for f in rows))
        r["counts_per_km2"]=dict(collections.Counter(f"{min(int(point(f)[0]//1000)*1000,119000)}_{min(int(point(f)[1]//1000)*1000,487000)}" for f in rows))
        r["null_attributes"]={k:sum((f.get("properties") or {}).get(k) in (None,"") for f in rows) for k in ("mastcode","bouwtype","eigenaar","bereikbaar")}
        rel=f"geodata/vector_sources/amsterdam/lichtpunten_r01_{stamp}.json.gz"
        p=ROOT/rel
        atomic_gzip(p,{"type":"FeatureCollection","cc6":{"source":URL,"layer":LAYER,"bbox_rd":BOX,"crs":"EPSG:28992","hits":n,"identity":r["identity"],"status":"candidate"},"features":rows})
        r["artifact"]=backup(p,"backup/"+rel)
        r["status"]="PASS" if r["identity"]["status"]=="PASS" else "INCONCLUSIVE"
        print("Lichtpunten:",len(rows),"dekking:",r["coverage_status"],"identiteit:",r["identity"]["status"],flush=True)
    except Exception as e:
        r["errors"].append(str(e));print("HOLD:",e,flush=True)
    e=ROOT/"evidence";out=e/f"CC6_LAMPS_R01_{stamp}.json.gz"
    atomic_gzip(out,r)
    try:backup(out,"evidence/"+out.name)
    except Exception as ex:print("Rapportback-up niet bevestigd; lokaal behouden:",ex,flush=True);return 2
    print("Rapport:",out,"status:",r["status"],flush=True)
    return 0 if r["status"]=="PASS" else 1
if __name__=="__main__":
    try:
        if sys.argv[1:]==["--self-test"]:selftest()
        elif len(sys.argv)==1:sys.exit(main())
        else:raise ValueError("Gebruik zonder argumenten of --self-test")
    except Exception as e:print("CC6:",e,file=sys.stderr,flush=True);sys.exit(1)
