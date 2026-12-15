#!/usr/bin/env python3
"""R03: reproduce validated current BGT selection offline; no source mutation or physical dedup."""
import collections as C, datetime, fcntl, gzip, hashlib, json, math, os, pathlib, shutil, subprocess, sys, tempfile, uuid
ROOT=pathlib.Path("/storage/emulated/0/Documents/CC6")
BOX=[113000,481000,120000,488000]
RESERVE=30_000_000_000
SRC={
 "paal":("geodata/vector_sources/bgt/paal_20261215T145245Z_32204dcc.json.gz","fe13432d9350104a86a2cc2790ef426a11ee619be55063e9bd8bedd67d21a7fe",47680,36449,"7f86902053f3311205fe61dad2820f290c9212f12f31f4aa3cb5f0ad2792707b"),
 "straatmeubilair":("geodata/vector_sources/bgt/straatmeubilair_20261215T145245Z_32204dcc.json.gz","c81f0c5a4b827c002f9f311fcfef8210daac43c48b39b835ade15b59eb997ba0",1956,1220,"4342bae9e060603ce5dd893321d9a3882d7f2196989192a34415f00a24ffdeab"),
 "amsterdam":("geodata/vector_sources/amsterdam/lichtpunten_r01_20261215T144613Z_93788b6f.json.gz","ec6af5a371f1125973ba81cc96557c6b92be8196bc59fa507ac041ff725c27ac",5291,None,None)}
def canonical(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def point(f):
    g=f["geometry"];x,y=g["coordinates"][:2]
    if g["type"]!="Point" or not all(type(v) in (int,float) and math.isfinite(v) for v in (x,y)) or not(BOX[0]<=x<=BOX[2] and BOX[1]<=y<=BOX[3]):raise ValueError("Ongeldige RD-puntgeometrie")
    return x,y
def read(layer):
    rel,h,n,_,_=SRC[layer];p=ROOT/rel
    raw=p.read_bytes()
    if sha(raw)!=h:raise ValueError("Bronhash wijkt af: "+layer)
    d=json.loads(gzip.decompress(raw));rows=d["features"]
    if len(rows)!=n or len({sha(canonical(f)) for f in rows})!=n:raise ValueError("Bronrecords wijken af: "+layer)
    for f in rows:point(f)
    return rows
def current(f):
    p=f["properties"]
    return p["eind_registratie"] is None and p["termination_date"] is None and p["status"]=="bestaand" and p["plus_status"] in (None,"bestaand")
def filtered(layer,rows):
    a=sorted((f for f in rows if current(f)),key=lambda f:f["properties"]["lokaal_id"])
    _,_,_,n,h=SRC[layer]
    if len(a)!=n or sha(canonical(a))!=h:raise ValueError("Selectie wijkt af van gecontroleerde referentie: "+layer)
    keys=[f["properties"]["lokaal_id"] for f in a]
    if not all(keys) or len(set(keys))!=n:raise ValueError("Actuele IDs niet uniek")
    return a
def rc(*a):
    p=subprocess.run(["rclone",*a,"--contimeout","15s","--timeout","60s","--retries","1"],capture_output=True,timeout=240)
    if p.returncode:raise RuntimeError(p.stderr.decode(errors="replace")[-2000:])
    return p.stdout
def save(rel,doc):
    raw=canonical(doc);p=ROOT/rel
    if shutil.disk_usage(ROOT).free-len(raw)<RESERVE:raise RuntimeError("Opslagreserve")
    p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists():
        if gzip.decompress(p.read_bytes())!=raw:raise RuntimeError("Bestemmingsconflict "+rel)
    else:
        fd,tmp=tempfile.mkstemp(prefix=".cc6-part-",dir=p.parent)
        try:
            with os.fdopen(fd,"wb") as f:f.write(gzip.compress(raw,mtime=0))
            if p.exists():raise RuntimeError("Bestemming verschenen")
            os.rename(tmp,p)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
    return p
def backup(p,rel):
    raw=p.read_bytes();md5=hashlib.md5(raw).hexdigest();remote="drive:CC6/"+rel
    rc("copyto",str(p),remote,"--immutable")
    item=json.loads(rc("lsjson",remote,"--stat","--hash"))
    md=next((v for k,v in (item.get("Hashes") or {}).items() if k.lower()=="md5"),None)
    if item.get("Size")!=len(raw) or md!=md5:raise ValueError("Back-up niet bevestigd")
    return {"path":str(p.relative_to(ROOT)),"bytes":len(raw),"sha256":sha(raw),"md5":md5,"backup":remote}
def write(rel,d):return backup(save(rel,d),"backup/"+rel)
def main():
    if not ROOT.is_dir() or not shutil.which("rclone"):raise RuntimeError("CC6 of rclone ontbreekt")
    lock=(pathlib.Path.home()/".cc6-migration.lock").open("a");fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"_"+uuid.uuid4().hex[:8]
    r={"schema":1,"stage":"lighting-current-r03","status":"INCONCLUSIVE","bbox_rd":BOX,"layers":{},"errors":[],"physical_completeness":"INCONCLUSIVE","source_coverage":"INCONCLUSIVE","osm":"NOT_RUN"}
    try:
        ams=read("amsterdam");bins=C.defaultdict(list)
        for f in ams:
            x,y=point(f);bins[math.floor(x/10),math.floor(y/10)].append((x,y,"ams-ovl:"+sha(canonical(f))))
        candidates=[]
        for layer in ("paal","straatmeubilair"):
            rows=read(layer);a=filtered(layer,rows);rel=f"geodata/derived/infrastructure/{layer}_current_r03_{SRC[layer][4][:12]}.json.gz"
            artifact=write(rel,{"schema":1,"bbox_rd":BOX,"crs":"EPSG:28992","source":SRC[layer][0],"source_sha256":SRC[layer][1],"scope":"current registration in R02 extract; not verified physical presence","features":a})
            hist=len(rows)-len(a);typ=C.Counter(str(f["properties"]["plus_type"] or "(onbekend)") for f in a)
            counts=C.Counter();holders=C.Counter();nearest=set();nearby=set()
            target="lichtmast" if layer=="paal" else "lichtpunt"
            for f in a:
                if f["properties"]["plus_type"]!=target:continue
                x,y=point(f);i,j=math.floor(x/10),math.floor(y/10)
                options=sorted((math.hypot(X-x,Y-y),k) for u in range(i-1,i+2) for v in range(j-1,j+2) for X,Y,k in bins[u,v] if math.hypot(X-x,Y-y)<=10)
                d,k=options[0] if options else (math.inf,None)
                cls="<=1" if d<=1 else "1-3" if d<=3 else "3-5" if d<=5 else "5-10" if d<=10 else ">10"
                counts[cls]+=1;holders[f["properties"]["bronhouder"]]+=1
                if k:nearest.add(k);nearby.update(k for _,k in options)
                candidates.append({"bgt_layer":layer,"lokaal_id":f["properties"]["lokaal_id"],"bronhouder":f["properties"]["bronhouder"],"rd":[x,y],"relatieve_hoogteligging":f["properties"]["relatieve_hoogteligging"],"type":target,"nearest_ams_cc6_id":k,"distance_m":round(d,3) if k else None,"class":cls,"ams_candidates_10m":len(options)})
            expected={"paal":{">10":34571,"5-10":573,"3-5":156,"1-3":47,"<=1":10},"straatmeubilair":{">10":9}}[layer]
            if dict(counts)!=expected:raise ValueError("Ruimtelijke vergelijking wijkt af van referentie: "+layer)
            r["layers"][layer]={"status":"PASS","raw":len(rows),"current":len(a),"excluded_historical":hist,"unique_current_ids":len(a),"unique_positions":len({point(f) for f in a}),"types":dict(typ),"light_holders":dict(holders),"distance_classes":dict(counts),"distinct_nearest_ams":len(nearest),"all_ams_within_10m":len(nearby),**artifact}
            print(layer,len(a),"actuele records;",hist,"historische buiten actieve selectie;",dict(counts),flush=True)
        if len(candidates)!=35366:raise ValueError("Onverwacht aantal lichtkandidaten")
        rel="geodata/derived/lighting/bgt_current_ams_candidates_r03.json.gz"
        r["comparison"]={"status":"PASS","count":len(candidates),**write(rel,{"schema":1,"bbox_rd":BOX,"scope":"proximity candidates only; no physical deduplication","amsterdam_source_sha256":SRC["amsterdam"][1],"bgt_source_sha256":{k:SRC[k][1] for k in ("paal","straatmeubilair")},"candidates":candidates})}
        r["status"]="PASS"
    except Exception as e:r["errors"].append(str(e));print("HOLD:",e,flush=True)
    r["free_bytes"]=shutil.disk_usage(ROOT).free
    p=save(f"evidence/CC6_BGT_CURRENT_R03_{stamp}.json.gz",r);backup(p,str(p.relative_to(ROOT)))
    print("Rapport:",p,"status:",r["status"],flush=True)
    return 0 if r["status"]=="PASS" else 1
if __name__=="__main__":
    try:sys.exit(main())
    except Exception as e:print("CC6:",e,file=sys.stderr,flush=True);sys.exit(1)
