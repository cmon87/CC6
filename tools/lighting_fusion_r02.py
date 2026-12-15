#!/usr/bin/env python3
"""Preserve Amsterdam lamp source records, fetch two BGT point classes, compare without merging."""
import collections, datetime, fcntl, gzip, hashlib, json, math, os, pathlib, shutil, subprocess, sys, tempfile, time, urllib.parse as u, urllib.request as q, uuid
ROOT=pathlib.Path("/storage/emulated/0/Documents/CC6")
BOX=(113000,481000,120000,488000)
SRC="geodata/vector_sources/amsterdam/lichtpunten_r01_20261215T144613Z_93788b6f.json.gz"
SHA="ec6af5a371f1125973ba81cc96557c6b92be8196bc59fa507ac041ff725c27ac"
NORM_SHA="0b04d71a149f7a06b7657a0a85e1e2a34d1a48b894c8f89a6b3768223ee6e8c4"
RD="http://www.opengis.net/def/crs/EPSG/0/28992"
BASE="https://api.pdok.nl/kadaster/bgt/ogc/v1/collections/"
RESERVE=30_000_000_000
def canonical(f):return json.dumps(f,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)
def digest(b):return hashlib.sha256(b).hexdigest()
def point(f):
    g=f.get("geometry") or {};c=g.get("coordinates")
    if g.get("type")!="Point" or not isinstance(c,list) or len(c)<2:raise ValueError("Geen punt")
    x,y=c[:2]
    if not all(type(v) in (float,int) and math.isfinite(v) for v in (x,y)) or not (BOX[0]<=x<=BOX[2] and BOX[1]<=y<=BOX[3]):raise ValueError("Punt buiten RD-bbox")
    return x,y
def normalize(rows):
    out=[];seen=set()
    for f in rows:
        point(f);k="ams-ovl:"+digest(canonical(f).encode())
        if k in seen:raise ValueError("Exact dubbel bronrecord")
        seen.add(k);out.append({"cc6_id":k,"source_feature":f})
    return sorted(out,key=lambda a:a["cc6_id"])
def rc(*a):
    p=subprocess.run(["rclone",*a,"--contimeout","15s","--timeout","60s","--retries","1"],capture_output=True,timeout=240)
    if p.returncode:raise RuntimeError(p.stderr.decode(errors="replace")[-2000:])
    return p.stdout
def save(rel,doc):
    data=gzip.compress(canonical(doc).encode(),mtime=0);p=ROOT/rel
    if shutil.disk_usage(ROOT).free-len(data)<RESERVE:raise RuntimeError("Opslagreserve")
    p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists():
        if p.read_bytes()!=data:raise RuntimeError("Bestemmingsconflict "+rel)
    else:
        fd,tmp=tempfile.mkstemp(prefix=".cc6-part-",dir=p.parent)
        try:
            with os.fdopen(fd,"wb") as f:f.write(data)
            if p.exists():raise RuntimeError("Bestemming verschenen")
            os.rename(tmp,p)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
    return p
def backup(p,rel):
    raw=p.read_bytes();md5=hashlib.md5(raw).hexdigest()
    remote="drive:CC6/"+rel;rc("copyto",str(p),remote,"--immutable")
    item=json.loads(rc("lsjson",remote,"--stat","--hash"))
    md=next((v for k,v in (item.get("Hashes") or {}).items() if k.lower()=="md5"),None)
    if item.get("Size")!=len(raw) or md!=md5:raise ValueError("Back-up niet bevestigd")
    return {"path":str(p.relative_to(ROOT)),"bytes":len(raw),"sha256":digest(raw),"md5":md5,"backup":remote}
def normalize_source():
    p=ROOT/SRC
    if not p.is_file():raise RuntimeError("Origineel lokaal ontbreekt; herstel eerst geverifieerde Drive-bron")
    raw=p.read_bytes()
    if digest(raw)!=SHA:raise ValueError("Amsterdam bronhash wijkt af")
    d=json.loads(gzip.decompress(raw));rows=d["features"]
    if len(rows)!=5291:raise ValueError("Bronaantal wijkt af")
    a=normalize(rows)
    if digest(canonical(a).encode())!=NORM_SHA or a!=normalize(reversed(rows)):raise ValueError("Normalisatie wijkt af van referentietest")
    if collections.Counter(canonical(f) for f in rows)!=collections.Counter(canonical(x["source_feature"]) for x in a):raise ValueError("Bronrecords gewijzigd")
    doc={"schema":1,"source":SRC,"source_sha256":SHA,"bbox_rd":BOX,"crs":"EPSG:28992","identity_scope":"deterministic snapshot record id; not a persistent physical asset id","records":a}
    path=save("geodata/derived/lighting/amsterdam_r01_"+NORM_SHA[:12]+".json.gz",doc)
    return a,{"status":"PASS","count":len(a),"unique_ids":len({x["cc6_id"] for x in a}),"source_preserved":True,"normalized_records_sha256":NORM_SHA,**backup(path,"backup/"+str(path.relative_to(ROOT)))}
def fetch(url,expected_path):
    for attempt in range(3):
        try:
            parsed=u.urlparse(url)
            if parsed.scheme!="https" or parsed.netloc!="api.pdok.nl" or parsed.path!=expected_path:raise ValueError("Onverwachte vervolg-URL")
            req=q.Request(url,headers={"User-Agent":"CC6-bgt-lighting/1.0","Accept":"application/geo+json, application/json"})
            with q.urlopen(req,timeout=60) as response:
                end=u.urlparse(response.geturl())
                if (end.scheme,end.netloc,end.path)!=(parsed.scheme,parsed.netloc,parsed.path):raise ValueError("Onverwachte redirect")
                raw=response.read(12*1024*1024+1)
                if len(raw)>12*1024*1024:raise ValueError("Paginalimiet bytes")
            d=json.loads(raw)
            if d.get("type")!="FeatureCollection" or not isinstance(d.get("features"),list):raise ValueError("Geen FeatureCollection")
            return d,len(raw)
        except (OSError,ValueError):
            if attempt==2:raise
            time.sleep(2*(attempt+1))
def extract(layer,stamp):
    endpoint=BASE+layer+"/items";path=u.urlparse(endpoint).path
    url=endpoint+"?"+u.urlencode({"f":"json","limit":1000,"bbox":",".join(map(str,BOX)),"bbox-crs":RD,"crs":RD})
    rows=[];visited=set();page_fingerprints=set();matched=set();size=0;pages=0
    while url:
        if url in visited or pages>=300:raise ValueError("Paginacyclus of veiligheidslimiet; geen volledige extractie")
        visited.add(url);d,n=fetch(url,path);size+=n;pages+=1
        if size>96*1024*1024:raise ValueError("96 MiB bronresponslimiet")
        fs=d["features"]
        if len(fs)>1000 or ("numberReturned" in d and str(d["numberReturned"])!=str(len(fs))):raise ValueError("Paginatelling inconsistent")
        h=digest(canonical(fs).encode())
        if fs and h in page_fingerprints:raise ValueError("Herhaalde pagina")
        page_fingerprints.add(h)
        for f in fs:point(f)
        rows.extend(fs)
        m=d.get("numberMatched")
        if type(m)==int and m>=0:matched.add(m)
        elif isinstance(m,str) and m.isdigit():matched.add(int(m))
        nxt=[x["href"] for x in d.get("links",[]) if x.get("rel")=="next" and isinstance(x.get("href"),str)]
        if len(nxt)>1 or (not fs and nxt):raise ValueError("Ambigue of lege vervolgpagina")
        url=u.urljoin(url,nxt[0]) if nxt else None
        print(layer,"pagina",pages,"records",len(rows),flush=True)
        if url:time.sleep(.2)
    if len(matched)>1 or (matched and len(rows)!=next(iter(matched))):raise ValueError("Brontotaal inconsistent")
    counts=collections.Counter(canonical(f) for f in rows)
    exact=sum(v-1 for v in counts.values())
    if exact:raise ValueError("Exact dubbele BGT-records tussen pagina's: "+str(exact))
    ids=collections.Counter(str((f.get("properties") or {}).get("lokaal_id") or f.get("id") or "") for f in rows)
    types=collections.Counter((str((f.get("properties") or {}).get("type") or ""),str((f.get("properties") or {}).get("plus_type") or "")) for f in rows)
    target="lichtmast" if layer=="paal" else "lichtpunt"
    def is_light(f):
        p=f.get("properties") or {}
        return any(str(p.get(k) or "").strip().casefold()==target for k in ("type","plus_type"))
    lights=[f for f in rows if is_light(f)]
    rel=f"geodata/vector_sources/bgt/{layer}_{stamp}.json.gz"
    doc={"schema":1,"source":endpoint,"bbox_rd":BOX,"crs":"EPSG:28992","features":rows,"scope":"all returned pages, not physical completeness"}
    p=save(rel,doc)
    r={"status":"PASS","count":len(rows),"pages":pages,"number_matched":next(iter(matched)) if matched else None,"coverage_status":"PASS" if matched else "INCONCLUSIVE","coverage_note":"Terminal next-link reached; independent source total unavailable if null","missing_ids":ids.get("",0),"duplicate_id_groups":sum(v>1 for k,v in ids.items() if k),"exact_duplicates":exact,"type_pairs":[{"type":k[0],"plus_type":k[1],"count":v} for k,v in types.most_common()],"light_candidates":len(lights),"classification_note":"Exact documented labels in type/plus_type; inspect observed types before accepting completeness",**backup(p,"backup/"+rel)}
    return lights,r
def comparison(ams,bgt):
    # Nearest registered Amsterdam point; no physical deduplication.
    bins=collections.defaultdict(list)
    for r in ams:
        x,y=point(r["source_feature"]);bins[(math.floor(x/10),math.floor(y/10))].append((x,y,r["cc6_id"]))
    out=[];counts=collections.Counter()
    for layer,f in bgt:
        x,y=point(f);i,j=math.floor(x/10),math.floor(y/10)
        choices=[]
        for a in range(i-1,i+2):
            for b in range(j-1,j+2):
                for X,Y,k in bins[(a,b)]:
                    dist=math.hypot(X-x,Y-y)
                    if dist<=10:choices.append((dist,k))
        choices.sort()
        near=choices[0] if choices else None
        label="within_1m" if near and near[0]<=1 else "within_3m" if near and near[0]<=3 else "within_5m" if near and near[0]<=5 else "within_10m" if near else "no_ams_within_10m"
        counts[layer+":"+label]+=1
        out.append({"bgt_layer":layer,"bgt_record_sha256":digest(canonical(f).encode()),"rd":[x,y],"nearest_ams_cc6_id":near[1] if near else None,"distance_m":round(near[0],3) if near else None,"candidate_matches_10m":len(choices),"class":label})
    return out,dict(counts)
def main():
    if not ROOT.is_dir() or not shutil.which("rclone"):raise RuntimeError("CC6 of rclone ontbreekt")
    lock=(pathlib.Path.home()/".cc6-migration.lock").open("a");fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"_"+uuid.uuid4().hex[:8]
    r={"schema":1,"stage":"lighting-fusion-r02","bbox_rd":BOX,"status":"INCONCLUSIVE","amsterdam":{"status":"NOT_RUN"},"bgt":{},"comparison":{"status":"NOT_RUN"},"osm":"NOT_RUN","errors":[]}
    try:
        ams,r["amsterdam"]=normalize_source();print("Amsterdam CC6-identificatie PASS:",len(ams),flush=True)
        all_lights=[]
        for layer in ("paal","straatmeubilair"):
            try:
                lights,r["bgt"][layer]=extract(layer,stamp);all_lights.extend((layer,f) for f in lights)
            except Exception as e:
                r["bgt"][layer]={"status":"INCONCLUSIVE","error":str(e)};print("HOLD",layer,e,flush=True)
        if all(r["bgt"].get(k,{}).get("status")=="PASS" for k in ("paal","straatmeubilair")):
            matches,counts=comparison(ams,all_lights)
            rel=f"geodata/derived/lighting/bgt_ams_candidates_{stamp}.json.gz"
            p=save(rel,{"schema":1,"scope":"candidate proximity only, no dedup or identity assertion","matches":matches})
            r["comparison"]={"status":"PASS","counts":counts,"candidate_count":len(matches),**backup(p,"backup/"+rel)}
            if all(x["coverage_status"]=="PASS" for x in r["bgt"].values()):r["status"]="PASS"
    except Exception as e:r["errors"].append(str(e));print("HOLD:",e,flush=True)
    r["free_bytes"]=shutil.disk_usage(ROOT).free
    p=save(f"evidence/CC6_LIGHTING_FUSION_R02_{stamp}.json.gz",r)
    backup(p,str(p.relative_to(ROOT)))
    print("Rapport:",p,"status:",r["status"],flush=True)
    return 0 if r["status"]=="PASS" else 1
if __name__=="__main__":
    try:sys.exit(main())
    except Exception as e:print("CC6:",e,file=sys.stderr,flush=True);sys.exit(1)
