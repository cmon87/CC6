#!/usr/bin/env python3
"""CC6 object-source audit: bounded metadata probes and complete municipal lamp extract."""
import collections, datetime, gzip, hashlib, json, os, pathlib, shutil, subprocess, sys, time, urllib.parse, urllib.request, uuid, xml.etree.ElementTree as ET, fcntl
ROOT=pathlib.Path("/storage/emulated/0/Documents/CC6")
BOX=(113000,481000,120000,488000)
RD="http://www.opengis.net/def/crs/EPSG/0/28992"
WFS_RD="urn:ogc:def:crs:EPSG::28992"
BGT="https://api.pdok.nl/kadaster/bgt/ogc/v1"
BAG="https://api.pdok.nl/kadaster/bag/ogc/v2"
AMS="https://api.data.amsterdam.nl/v1/wfs/"
BBOX=",".join(map(str,BOX))
PREFIXES=("bak","begroeidterreindeel","bord","gebouwinstallatie","installatie","kast","kunstwerkdeel","mast","onbegroeidterreindeel","ondersteunendwaterdeel","ondersteunendwegdeel","overbruggingsdeel","overigbouwwerk","paal","pand","put","scheiding","sensor","spoor","straatmeubilair","tunneldeel","vegetatieobject","waterdeel","waterinrichtingselement","wegdeel","weginrichtingselement")
WFS_LAYERS=[("leidingeninfrastructuur","amsterdam_ovl_lichtpunten"),("bomen/","stamgegevens")]+[("objectenopenbareruimte/",n) for n in ("groenobjecten","terreindeel","hekken","roosters","waterobjecten","afvalbakken")]
LIMIT=16*1024*1024

def request(url,params=None):
    if params: url+="?"+urllib.parse.urlencode(params)
    for attempt in range(2):
        try:
            req=urllib.request.Request(url,headers={"User-Agent":"CC6-source-audit/1.0","Accept":"application/json, application/geo+json, application/xml, text/xml, */*"})
            with urllib.request.urlopen(req,timeout=45) as r:
                body=r.read(LIMIT+1)
                if len(body)>LIMIT:raise ValueError("Responslimiet overschreden")
                final=r.geturl()
                if urllib.parse.urlparse(final).scheme!="https":raise ValueError("Onveilige redirect")
                return body,final
        except (OSError,ValueError) as e:
            if attempt:raise
            time.sleep(2)

def obj(url,params=None):
    raw,actual=request(url,params);d=json.loads(raw)
    if not isinstance(d,dict):raise ValueError("Geen JSON-object")
    return d,actual

def features(d):
    f=d.get("features")
    if d.get("type")!="FeatureCollection" or not isinstance(f,list):raise ValueError("Geen FeatureCollection")
    if d.get("numberReturned") is not None and d["numberReturned"]!=len(f):raise ValueError("numberReturned wijkt af")
    return f

def count_value(x):
    if isinstance(x,int) and not isinstance(x,bool) and x>=0:return x
    if isinstance(x,str) and x.isdigit():return int(x)
    return None

def sample_fields(f):
    return {"property_keys":sorted({k for x in f for k in (x.get("properties") or {})}),"geometry_types":sorted({(x.get("geometry") or {}).get("type","NULL") for x in f})}

def ogc_sample(base,layer):
    d,url=obj(base+"/collections/"+urllib.parse.quote(layer,safe="")+"/items",{"f":"json","limit":1,"bbox":BBOX,"bbox-crs":RD,"crs":RD})
    f=features(d);n=count_value(d.get("numberMatched"))
    if n is not None and n<len(f):raise ValueError("Aantal inconsistent")
    if len(f)>1:raise ValueError("Server negeert samplelimiet")
    return {"source":url,"status":"PASS","scope":"bronrespons, geen volledige extractie","number_matched":n,"sample_count":len(f),**sample_fields(f)}

def wfs_args(layer):
    return {"SERVICE":"WFS","VERSION":"2.0.0","REQUEST":"GetFeature","TYPENAMES":"app:"+layer,"BBOX":BBOX+","+WFS_RD,"SRSNAME":WFS_RD}

def hits(base,layer):
    raw,_=request(base,{**wfs_args(layer),"RESULTTYPE":"hits"})
    d=ET.fromstring(raw)
    if d.tag.split("}")[-1]!="FeatureCollection":raise ValueError("WFS hits geen FeatureCollection")
    return count_value(d.attrib.get("numberMatched"))

def wfs_sample(service,layer):
    base=AMS+service;n=hits(base,layer)
    d,url=obj(base,{**wfs_args(layer),"COUNT":1,"OUTPUTFORMAT":"geojson"})
    f=features(d)
    if len(f)>1 or (n is not None and n<len(f)):raise ValueError("WFS sample inconsistent")
    return {"source":url,"status":"PASS","scope":"bronrespons, geen volledige extractie","number_matched":n,"sample_count":len(f),**sample_fields(f)}

def point(f):
    g=f.get("geometry") or {};c=g.get("coordinates")
    if g.get("type")!="Point" or not isinstance(c,list) or len(c)<2:raise ValueError("Geen lichtpuntgeometrie")
    x,y=c[:2]
    if not (isinstance(x,(int,float)) and isinstance(y,(int,float)) and BOX[0]<=x<=BOX[2] and BOX[1]<=y<=BOX[3]):raise ValueError("Punt buiten RD-bbox of CRS niet RD")
    return x,y

def rc(*a):
    p=subprocess.run(["rclone",*a,"--contimeout","15s","--timeout","60s","--retries","1"],capture_output=True,timeout=180)
    if p.returncode:raise RuntimeError(p.stderr.decode(errors="replace")[-2000:])
    return p.stdout

def backup(p,rel):
    remote="drive:CC6/"+rel;data=p.read_bytes()
    md5=hashlib.md5(data).hexdigest();sha=hashlib.sha256(data).hexdigest()
    rc("copyto",str(p),remote,"--immutable")
    item=json.loads(rc("lsjson",remote,"--stat","--hash"))
    remote_md5=next((v for k,v in (item.get("Hashes") or {}).items() if k.lower()=="md5"),None)
    if item.get("Size")!=len(data) or remote_md5!=md5:raise ValueError("Drive-back-up niet bevestigd")
    return {"bytes":len(data),"sha256":sha,"md5":md5,"backup":remote}

def lamps(stamp):
    base=AMS+"leidingeninfrastructuur";layer="amsterdam_ovl_lichtpunten"
    total=hits(base,layer)
    if total is None or total<=0 or total>100000:raise ValueError("Geen plausibel bevestigd WFS-totaal; extractie niet gestart")
    if shutil.disk_usage(ROOT).free<30_000_000_000+128*1024*1024:raise ValueError("Opslagreserve")
    seen=set();rows=[];codes=collections.Counter();types=collections.Counter();grid=collections.Counter();nulls=collections.Counter()
    while len(rows)<total:
        print(f"Lichtpunten {len(rows)}/{total}",flush=True)
        d,_=obj(base,{**wfs_args(layer),"COUNT":min(1000,total-len(rows)),"STARTINDEX":len(rows),"SORTBY":"id","OUTPUTFORMAT":"geojson"})
        batch=features(d)
        if not batch or len(batch)>min(1000,total-len(rows)):raise ValueError("WFS pagina leeg of onverwacht groot")
        for f in batch:
            p=f.get("properties") or {};key=p.get("id")
            if key is None:key=f.get("id")
            if key is None or str(key) in seen:raise ValueError("Ontbrekend/dubbel lichtpunt-ID")
            x,y=point(f);seen.add(str(key));rows.append(f)
            codes[str(p.get("mastcode") or "(onbekend)")]+=1
            types[str(p.get("bouwtype") or "(onbekend)")]+=1
            for k in ("mastcode","bouwtype","eigenaar","bereikbaar"):
                if p.get(k) in (None,""):nulls[k]+=1
            grid[f"{min(int(x//1000)*1000,119000)}_{min(int(y//1000)*1000,487000)}"]+=1
        time.sleep(.2)
    if len(seen)!=total or hits(base,layer)!=total:raise ValueError("WFS-totaal wijzigde tijdens extractie")
    rel=f"geodata/vector_sources/amsterdam/lichtpunten_{stamp}.json.gz";p=ROOT/rel
    p.parent.mkdir(parents=True,exist_ok=True)
    with gzip.open(p,"xt",encoding="utf-8") as out:
        json.dump({"schema":1,"source":base,"typename":"app:"+layer,"bbox_rd":BOX,"crs":"EPSG:28992","count":total,"features":rows},out,ensure_ascii=False,separators=(",",":"))
    return {"status":"PASS","scope":"volledige extractie volgens WFS hits/IDs/bbox; geen bewijs fysieke volledigheid","path":rel,"number_matched":total,"unique_ids":len(seen),"mastcode":dict(codes),"bouwtype":dict(types),"null_attributes":dict(nulls),"counts_per_km2":dict(grid),**backup(p,"backup/"+rel)}

def main():
    if not ROOT.is_dir() or not shutil.which("rclone"):raise RuntimeError("CC6-map of rclone ontbreekt")
    lock=(pathlib.Path.home()/".cc6-migration.lock").open("a");fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"_"+uuid.uuid4().hex[:8]
    report={"schema":1,"stage":"object-source-audit","bbox_rd":BOX,"utc":stamp,"bgt_catalog":[],"bgt":{},"bag":{},"amsterdam":{},"lamps":{"status":"NOT_RUN"}}
    print("CC6 bronaudit: 7 x 7 km, geen grote rasterdownloads.",flush=True)
    def probe(label,fn,*args):
        print("Bronproef:",label,flush=True)
        try:return fn(*args)
        except Exception as e:
            print("  INCONCLUSIVE:",e,flush=True);return {"status":"INCONCLUSIVE","error":str(e)}
    try:
        d,_=obj(BGT+"/collections",{"f":"json"});cs=d.get("collections")
        if not isinstance(cs,list) or not cs:raise ValueError("BGT-catalogus ontbreekt")
        report["bgt_catalog"]=[{"id":x["id"],"title":x.get("title"),"description":x.get("description")} for x in cs]
        report["bgt_catalog_status"]="PASS"
        for c in report["bgt_catalog"]:
            name=c["id"]
            if any(name==p or name.startswith(p+"_") for p in PREFIXES) and "historisch" not in str(c.get("title","")).lower():
                report["bgt"][name]=probe("BGT "+name,ogc_sample,BGT,name)
        report["bgt_unselected"]=[x["id"] for x in report["bgt_catalog"] if x["id"] not in report["bgt"]]
    except Exception as e:report["bgt_catalog_status"]="INCONCLUSIVE";report["bgt_catalog_error"]=str(e)
    report["bag"]["pand"]=probe("BAG pand",ogc_sample,BAG,"pand")
    for service,layer in WFS_LAYERS:
        report["amsterdam"][layer]=probe("Amsterdam "+layer,wfs_sample,service,layer)
    if report["amsterdam"]["amsterdam_ovl_lichtpunten"].get("status")=="PASS":
        report["lamps"]=probe("volledige lichtpuntenextractie",lamps,stamp)
    report["status"]="PASS" if report["lamps"].get("status")=="PASS" and report.get("bgt_catalog_status")=="PASS" and report["bgt"] and all(x.get("status")=="PASS" for group in ("bgt","bag","amsterdam") for x in report[group].values()) else "INCONCLUSIVE"
    report["remaining"]=["AHN per-tegel bronversie en resolutie","3DBAG regionale extractie","OSM volledige regionale extractie","volledige BGT/BAG/boom/groen extractie","ruimtelijke vergelijking lichtpunten","fysieke volledigheid en licenties"]
    e=ROOT/"evidence";e.mkdir(exist_ok=True)
    out=e/f"CC6_SOURCE_AUDIT_R00_{stamp}.json.gz"
    with gzip.open(out,"xt",encoding="utf-8") as f:json.dump(report,f,ensure_ascii=False)
    print("Rapport:",out,"status:",report["status"],flush=True)
    try:backup(out,"evidence/"+out.name)
    except Exception as ex:print("Rapportback-up niet bevestigd; lokaal behouden:",ex,flush=True);return 2
    return 0 if report["status"]=="PASS" else 1
if __name__=="__main__":
    try:sys.exit(main())
    except Exception as ex:print("CC6:",ex,file=sys.stderr,flush=True);sys.exit(1)
