#!/usr/bin/env python3
"""Verify all 98 CC6 orthophotos on-device; resumable, no source changes."""
import datetime, fcntl, gzip, hashlib, json, os, pathlib, re, shutil, subprocess, sys, tempfile, time, uuid

ROOT=pathlib.Path("/storage/emulated/0/Documents/CC6")
SHARED=ROOT.parent.parent
E=ROOT/"evidence"
RESERVE=30_000_000_000
REPORTS=[
("CC6_MIGRATION_GEO_R00_20261215T140307Z_bbafb3e0.json.gz","fb1d3a04aab4b399664ba875f00917e375e5e6bf2f76764525e57aa52a0c7575"),
("CC6_CIR_SUPPLEMENT_R00_20261215T142457Z_e7cc6e36.json.gz","233be2c91d6348be160d5d0bca69f48fa106b03f531ea8abffc780754d2593f5")]
TILE=re.compile(r"2026_(\d+)_(\d+)_(RGB|CIR)_JPEG_hrl\.tif")
CHECKPOINT=E/"CC6_GDAL_R00_checkpoint.json"
SCHEMA=1

def sha(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(4*1024*1024),b""): h.update(b)
    return h.hexdigest()
def load(p):
    with gzip.open(p,"rt",encoding="utf-8") as f:return json.load(f)
def rc(*a):
    p=subprocess.run(["rclone",*a,"--contimeout","15s","--timeout","60s","--retries","1"],capture_output=True,timeout=180)
    if p.returncode:raise RuntimeError(p.stderr.decode(errors="replace")[-2000:])
    return p.stdout
def atomic(p,data):
    fd,name=tempfile.mkstemp(prefix=".cc6-check-",dir=p.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(data,f,ensure_ascii=False)
        os.replace(name,p)
    finally:
        if os.path.exists(name):os.unlink(name)
def execute(cmd,timeout=300):
    return subprocess.run(cmd,capture_output=True,text=True,timeout=timeout,env={**os.environ,"GDAL_PAM_ENABLED":"NO","GDAL_CACHEMAX":"128","GDAL_NUM_THREADS":"1","LC_ALL":"C"})
def checked(cmd,timeout=300):
    p=execute(cmd,timeout)
    if p.returncode or re.search(r"(?im)^\s*(ERROR|FAILURE)\b",p.stderr):
        raise RuntimeError(f"{cmd[0]} rc={p.returncode}: {p.stderr[-3000:]}")
    return p
def environment():
    if not all(shutil.which(x) for x in ("gdalinfo","gdal_create")):
        print("GDAL ontbreekt; officiële Termux-pakketbron controleren.",flush=True)
        if not shutil.which("apt-get"):raise RuntimeError("apt-get ontbreekt")
        if shutil.disk_usage(ROOT).free<RESERVE+2_000_000_000:raise RuntimeError("Opslagreserve voor installatie")
        cmd=["apt-get","-s","install","--no-install-recommends","gdal"]
        sim=execute(cmd,90)
        if sim.returncode:
            print("Pakketindex vernieuwen; geen algemene systeemupgrade.",flush=True)
            p=subprocess.run(["apt-get","update"],timeout=240)
            if p.returncode:raise RuntimeError("apt-get update mislukt")
            sim=execute(cmd,90)
        if sim.returncode:raise RuntimeError("GDAL-installatieplan niet beschikbaar: "+sim.stderr[-2000:])
        if re.search(r"(?m)^Remv ",sim.stdout):raise RuntimeError("Installatie zou pakketten verwijderen; HOLD")
        print(sim.stdout,flush=True)
        p=subprocess.run(["apt-get","-y","--no-remove","install","--no-install-recommends","gdal"],timeout=900)
        if p.returncode:raise RuntimeError("GDAL-installatie mislukt")
    version=checked(["gdalinfo","--version"],30).stdout.strip()
    with tempfile.TemporaryDirectory(prefix="cc6-gdal-",dir=pathlib.Path.home()) as d:
        path=str(pathlib.Path(d)/"probe.tif")
        checked(["gdal_create","-of","GTiff","-outsize","16","16","-bands","3","-burn","40","-a_srs","EPSG:28992","-a_ullr","118000","482000","118000.8","481999.2","-co","COMPRESS=JPEG",path],60)
        p=checked(["gdalinfo","-json","-checksum",path],60)
        j=json.loads(p.stdout)
        if j.get("size")!=[16,16] or len(j.get("bands",[]))!=3 or any(not isinstance(b.get("checksum"),int) or b["checksum"]<=0 for b in j["bands"]):
            raise RuntimeError("Onafhankelijke JPEG/GeoTIFF-decoderproef niet geslaagd")
    print("Onafhankelijke GDAL-proef PASS:",version,flush=True)
    return version

def expected_tiles():
    data=[]
    for n,h in REPORTS:
        p=E/n
        if not p.is_file():raise RuntimeError("Eerder bewijs ontbreekt: "+n)
        if sha(p)!=h:raise RuntimeError("Bewijsbestand wijkt af: "+n)
        d=load(p)
        if d.get("status")!="PASS":raise RuntimeError("Eerder rapport niet PASS")
        data.extend(d["files"] if "files" in d else [d["file"]])
    seen=set()
    for r in data:
        p=pathlib.PurePosixPath(r["path"]);m=TILE.fullmatch(p.name)
        if not m or p.is_absolute() or ".." in p.parts:raise RuntimeError("Onverwacht tegelpad: "+str(p))
        x,y,k=m.groups();x=int(x);y=int(y)
        if str(p)!=f"geodata/PDOK_2026_ORIGINEEL/{k}/{p.name}":raise RuntimeError("Verkeerd tegelpad")
        if (x,y,k) in seen:raise RuntimeError("Dubbele tegel")
        seen.add((x,y,k))
    want={(x,y,k) for x in range(113000,120000,1000) for y in range(481000,488000,1000) for k in ("RGB","CIR")}
    if seen!=want or len(data)!=98:raise RuntimeError("Onvolledige dekking")
    return sorted(data,key=lambda x:x["path"])

def verify(r):
    p=ROOT/r["path"];st=p.stat()
    if st.st_size!=r["bytes"] or sha(p)!=r["sha256"]:raise RuntimeError("Bestandsmaat/SHA256 wijkt af")
    m=TILE.fullmatch(p.name);x,y=map(int,m.groups()[:2])
    q=checked(["gdalinfo","-json","-checksum",str(p)],1800)
    j=json.loads(q.stdout)
    if j.get("driverShortName")!="GTiff" or j.get("size")!=[20000,20000] or len(j.get("bands",[]))!=3:
        raise RuntimeError("Onverwachte driver, afmetingen of banden")
    gt=j.get("geoTransform",[])
    if len(gt)!=6 or any(abs(a-b)>1e-6 for a,b in zip(gt,[x,.05,0,y+1000,0,-.05])):raise RuntimeError("Geotransform wijkt af")
    wkt=j.get("coordinateSystem",{}).get("wkt","")
    if not re.search(r'(?:ID|AUTHORITY)\s*\[\s*"EPSG"\s*,\s*"?28992"?\s*\]',wkt):raise RuntimeError("EPSG:28992 niet bevestigd")
    bands=j["bands"];checks=[b.get("checksum") for b in bands]
    if any(b.get("type")!="Byte" for b in bands) or any(type(c)!=int or not 0<=c<=65535 for c in checks):
        raise RuntimeError("Niet alle bandchecksums geldig")
    after=p.stat()
    if (st.st_size,st.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):raise RuntimeError("Bestand gewijzigd tijdens test")
    return {"path":r["path"],"status":"PASS","bytes":st.st_size,"mtime_ns":st.st_mtime_ns,"sha256":r["sha256"],"checksums":checks,"bbox":[x,y,x+1000,y+1000],"stderr":q.stderr[-1000:]}

def source_inventory():
    home=pathlib.Path.home();roots=[]
    for base in (home,SHARED/"Documents",SHARED/"Download"):
        try:
            roots.extend(p for p in base.iterdir() if p.is_dir() and p.name.lower().startswith(("cc5","cc6","pdok","radion","ahn","bag","bgt")))
        except OSError:pass
    roots.append(SHARED/"Download"/"Model")
    found=[];errors=[];seen=set()
    for root in roots:
        if not root.is_dir():continue
        for directory,dirs,names in os.walk(root,followlinks=False,onerror=lambda e:errors.append(str(e))):
            dirs[:]=[d for d in dirs if d.lower() not in (".git","node_modules","__pycache__","bm-2026-ortho","pdok_2026_origineel","evidence","exports","cache")]
            for name in names:
                if not re.search(r"(^|[_-])(ahn|bag|bgt|dsm|dtm|osm|brp|hoogte|relief)([_\-.]|$)",name,re.I):continue
                p=pathlib.Path(directory)/name
                try:
                    key=str(p.resolve())
                    if key not in seen and p.is_file() and not p.is_symlink():
                        seen.add(key);found.append({"path":str(p),"bytes":p.stat().st_size})
                except OSError as e:errors.append(str(e))
    return {"scope":"Gerichte lokale projectmappen; geen volledige telefooninventaris, geen coverageclaim","files":found,"errors":errors}

def main():
    print("CC6: GDAL-installatie indien nodig, onafhankelijke proef, 98 tegeldecoderingen. Geen bronbestanden verwijderen.",flush=True)
    if not ROOT.is_dir():raise RuntimeError("CC6-map ontbreekt")
    E.mkdir(exist_ok=True)
    lock=(pathlib.Path.home()/".cc6-migration.lock").open("a");fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    report={"schema":SCHEMA,"stage":"gdal-full-decode","environment":"NOT_RUN","tiles":[],"errors":[],"status":"INCONCLUSIVE"}
    try:
        rows=expected_tiles()
        report["expected_count"]=len(rows);report["input_reports"]=REPORTS
        try:
            version=environment();report.update({"environment":"PASS","gdal_version":version})
        except Exception as e:
            report.update({"environment":"ENV_BLOCKED","environment_error":str(e)})
            raise
        cache={"schema":SCHEMA,"gdal_version":version,"reports":[list(x) for x in REPORTS],"results":{}}
        if CHECKPOINT.is_file():
            try:
                old=json.loads(CHECKPOINT.read_text())
                if all(old.get(k)==cache[k] for k in ("schema","gdal_version","reports")):cache["results"]=old.get("results",{})
            except (OSError,ValueError):pass
        for i,r in enumerate(rows,1):
            t=time.monotonic();name=r["path"];p=ROOT/name;prior=cache["results"].get(name,{})
            try:
                st=p.stat()
                if prior.get("status")=="PASS" and prior.get("sha256")==r["sha256"] and prior.get("bytes")==st.st_size==r["bytes"] and prior.get("mtime_ns")==st.st_mtime_ns:
                    result={**prior,"reused":True}
                else:
                    print(f"[{i}/98] Decoderen: {p.name}",flush=True)
                    result=verify(r);result["seconds"]=round(time.monotonic()-t,2);result["reused"]=False
                cache["results"][name]=result
            except Exception as e:
                result={"path":name,"status":"INCONCLUSIVE","error":str(e)}
                cache["results"][name]=result
                print(f"[{i}/98] HOLD: {e}",flush=True)
            report["tiles"].append(result);atomic(CHECKPOINT,cache)
            if result["status"]=="PASS":print(f"[{i}/98] PASS"+(" (bestaand bewijs)" if result.get("reused") else ""),flush=True)
            if shutil.disk_usage(ROOT).free<RESERVE:raise RuntimeError("Opslagreserve onderschreden")
        report["status"]="PASS" if len(report["tiles"])==98 and all(t["status"]=="PASS" for t in report["tiles"]) else "INCONCLUSIVE"
    except Exception as e:
        report["errors"].append(str(e));print("Gestopt:",e,flush=True)
    report["source_inventory"]=source_inventory()
    report["free_bytes"]=shutil.disk_usage(ROOT).free
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"_"+uuid.uuid4().hex[:8]
    out=E/f"CC6_GDAL_VALIDATION_R00_{stamp}.json.gz"
    with gzip.open(out,"wt",encoding="utf-8") as f:json.dump(report,f,ensure_ascii=False)
    print("Rapport:",out,"status:",report["status"],flush=True)
    try:rc("copyto",str(out),"drive:CC6/evidence/"+out.name,"--immutable")
    except Exception as e:print("Drive-upload niet bevestigd; lokaal behouden:",e,flush=True);return 2
    return 0 if report["status"]=="PASS" else 1
if __name__=="__main__":
    try:sys.exit(main())
    except Exception as e:print("CC6:",e,file=sys.stderr,flush=True);sys.exit(1)
