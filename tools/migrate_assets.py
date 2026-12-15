#!/usr/bin/env python3
"""Stage two: selected references, verified backups, bounded GeoTIFF probes."""
import datetime, fcntl, gzip, hashlib, json, os, pathlib, shutil, subprocess, sys, tempfile, uuid, re

ROOT=pathlib.Path("/storage/emulated/0/Documents/CC6")
SHARED=ROOT.parent.parent
WEB=ROOT.parent/"CC5.1"/"web"
RESERVE=30_000_000_000
PREVIOUS="CC6_MIGRATION_GEO_R00_20261215T140307Z_bbafb3e0.json.gz"
TREEBASE="drive:CC_ARCHIEF/CC5/Vegetation_Lab_R01/"
D2BASE="drive:CC_ARCHIEF/D2_R36_CC51_HANDOFF/"
TREES=[
("OAK_01.glb",63008380,"2bdd14315e1eaffdb2eae1fd4fd54791f80acb23d46b77c85013b9a88b5ec3fd"),
("OAK_02.glb",58602136,"d0ebe539c575638bf0c452bc322cd97bbbd0112aecd7d6f545e5480ca4767988"),
("SPRUCE_01.glb",29048192,"ead2cf020f3cdf210ca58498219b11e981378b0d8740515ac91b81a28192d44d"),
("SPRUCE_02.glb",24723336,"93ff8e02fba9048232b6423932d44306908f672a66d994261b43d73bd715ad8a"),
("SPRUCE_03.glb",31687068,"1f84de4f09380a70d44ddbc105c664e026374c071b7da098b5421e0337a2632c"),
("SPRUCE_04.glb",30714132,"e5a00b726e36e30279f8d881b688efb05f0f1f30e0b20c94b86949d8505a4027")]
LOCAL=[
(WEB/"muziek.mp3","assets/audio/muziek.mp3",2821895),
(WEB/"route_r31q.js","assets/reference/cc51/route_r31q.js",6974),
(WEB/"film_data.json","assets/reference/cc51/film_data.json",3286973),
(WEB/"camera_r26.json","assets/reference/cc51/camera_r26.json",660632),
(WEB/"plan_v25.json","assets/reference/cc51/plan_v25.json",13792),
(WEB/"rit_c_v39.json","assets/reference/cc51/rit_c_v39.json",133640),
(ROOT.parent/"Flat_Lab"/"cc_brutalist_oorlogsschade_v2.glb","assets/models/radion/cc_brutalist_oorlogsschade_v2.glb",75317248)]
D2=[("D2_HYBRID_BAKE_R01.zip",5334210),("CC5_D2_R03_TEST.zip",96869),("r36-proof.json",12644),("bundle.json",1184),("MANIFEST.json",11968)]
def run(cmd,timeout=180):
    p=subprocess.run(cmd,capture_output=True,timeout=timeout)
    if p.returncode: raise RuntimeError(p.stderr.decode(errors="replace")[-2000:] or str(cmd))
    return p.stdout
def rc(*a,timeout=180):
    return run(["rclone",*a,"--contimeout","15s","--timeout","60s","--retries","1"],timeout)
def hashes(p):
    s=hashlib.sha256();m=hashlib.md5()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(4*1024*1024),b""): s.update(b);m.update(b)
    return s.hexdigest(),m.hexdigest()
def stat_remote(remote):
    x=json.loads(rc("lsjson",remote,"--stat","--hash"))
    md5=next((v for k,v in (x.get("Hashes") or {}).items() if k.lower()=="md5"),None)
    if not md5 or x.get("IsDir"): raise RuntimeError("Geen unieke verifieerbare Drive-hash: "+remote)
    return x["Size"],md5
def stage(src,rel,n,expected=None):
    dst=ROOT/rel
    if isinstance(src,pathlib.Path):
        if not src.is_file() or src.stat().st_size!=n: raise RuntimeError("Bronmaat wijkt af: "+str(src))
        sha,md5=hashes(src)
        backup="drive:CC6/backup/"+rel
    else:
        size,md5=stat_remote(src)
        if size!=n: raise RuntimeError("Drive-maat wijkt af: "+src)
        sha=expected;backup=src
    if dst.exists():
        a,b=hashes(dst)
        if dst.stat().st_size!=n or b!=md5 or (sha and a!=sha): raise RuntimeError("Bestemmingsconflict: "+rel)
    else:
        if shutil.disk_usage(ROOT).free-n<RESERVE: raise RuntimeError("30 GB opslagreserve")
        dst.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(prefix=".cc6-part-",dir=dst.parent);os.close(fd);tmp=pathlib.Path(tmp)
        try:
            if isinstance(src,pathlib.Path): shutil.copyfile(src,tmp)
            else: rc("copyto",src,str(tmp),timeout=300)
            a,b=hashes(tmp)
            if tmp.stat().st_size!=n or b!=md5 or (sha and a!=sha): raise RuntimeError("Kopie-hash wijkt af: "+rel)
            if dst.exists(): raise RuntimeError("Bestemming verschenen: "+rel)
            tmp.rename(dst)
        finally:
            if tmp.exists(): tmp.unlink()
    if isinstance(src,pathlib.Path):
        rc("copyto",str(dst),backup,"--immutable",timeout=300)
    if stat_remote(backup)!=(n,md5): raise RuntimeError("Back-up niet bevestigd: "+backup)
    return {"path":rel,"source":str(src),"bytes":n,"sha256":a,"md5":b,"backup":backup,"status":"PASS","role":"candidate_reference","license_status":"INCONCLUSIVE"}
def geo_probe(f):
    p=ROOT/f["path"]
    if not p.is_file() or p.stat().st_size!=f["bytes"]: raise RuntimeError("Bestand ontbreekt of maat gewijzigd")
    info=json.loads(run(["gdalinfo","--config","GDAL_PAM_ENABLED","NO","-json",str(p)],60))
    if info.get("size")!=[20000,20000] or len(info.get("bands",[]))!=3: raise RuntimeError("Afmetingen/banden wijken af")
    match=re.search(r"2026_(\d+)_(\d+)_",p.name)
    x,y=map(int,match.groups())
    expected=[x,.05,0,y+1000,0,-.05]
    if len(info.get("geoTransform",[]))!=6 or any(abs(a-b)>1e-6 for a,b in zip(info["geoTransform"],expected)): raise RuntimeError("Geotransform wijkt af")
    wkt=info.get("coordinateSystem",{}).get("wkt","")
    if not re.search(r'(?:ID|AUTHORITY)\s*\[\s*"EPSG"\s*,\s*"?28992"?\s*\]',wkt): raise RuntimeError("EPSG 28992 niet bevestigd")
    sample=run(["gdallocationinfo","--config","GDAL_PAM_ENABLED","NO","-valonly",str(p),"10000","10000"],60).decode().split()
    if len(sample)!=3 or any(not 0<=float(v)<=255 for v in sample): raise RuntimeError("Centrumsample ongeldig")
    return {"path":f["path"],"status":"PASS","scope":"metadata en 1 pixel, geen volledige decodering"}
def main():
    print("CC6 R00: selectie, GeoTIFF-proef en herstelproef; geen bronverwijdering.",flush=True)
    if not ROOT.is_dir() or not shutil.which("rclone"): raise RuntimeError("CC6-map of rclone ontbreekt")
    lock=(pathlib.Path.home()/".cc6-migration.lock").open("a");fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    e=ROOT/"evidence";e.mkdir(exist_ok=True)
    old=e/PREVIOUS
    if not old.is_file(): raise RuntimeError("Eerder bewijs ontbreekt: "+str(old))
    with gzip.open(old,"rt",encoding="utf-8") as f: prev=json.load(f)
    if prev.get("status")!="PASS" or len(prev.get("files",[]))!=97 or prev.get("manifest_sha256")!="060d3ac4e101340979e518bcba78172deb71a4ffa199d4465ff3b1334c98b6cb": raise RuntimeError("Onverwacht eerder bewijs")
    report={"schema":1,"stage":"reference-migration","previous":PREVIOUS,"files":[],"geo":[],"errors":[],"restore":{"status":"NOT_RUN"},"full_pixel_decode":"NOT_RUN","missing_cir":"2026_118000_481000_CIR_JPEG_hrl.tif"}
    todo=LOCAL+[(TREEBASE+n,"assets/models/vegetation/"+n,s,h) for n,s,h in TREES]+[(D2BASE+n,"assets/reference/d2_r36/"+n,s) for n,s in D2]
    for i,item in enumerate(todo,1):
        print(f"[{i}/{len(todo)}] {item[1]}",flush=True)
        try: report["files"].append(stage(*item))
        except Exception as ex: report["errors"].append({"path":item[1],"error":str(ex)});print("Niet overgenomen:",ex,flush=True)
    if shutil.which("gdalinfo") and shutil.which("gdallocationinfo"):
        print("GDAL:",run(["gdalinfo","--version"]).decode().strip(),flush=True)
        for i,f in enumerate(prev["files"],1):
            if i==1 or i%10==0: print(f"GeoTIFF-proef {i}/97",flush=True)
            try: report["geo"].append(geo_probe(f))
            except Exception as ex: report["geo"].append({"path":f["path"],"status":"INCONCLUSIVE","error":str(ex)})
        report["geo_status"]="PASS" if all(x["status"]=="PASS" for x in report["geo"]) else "INCONCLUSIVE"
    else:
        report["geo_status"]="ENV_BLOCKED";print("GDAL CLI ontbreekt; geen nieuwe installatie of volledige decodering gestart.",flush=True)
    # Restore a single smallest orthophoto; no permanent second copy.
    target=min(prev["files"],key=lambda x:x["bytes"])
    print("Herstelproef:",target["path"],flush=True)
    try:
        if shutil.disk_usage(ROOT).free-target["bytes"]<RESERVE: raise RuntimeError("Opslagreserve")
        with tempfile.TemporaryDirectory(prefix="cc6-restore-",dir=pathlib.Path.home()) as tmp:
            dst=pathlib.Path(tmp)/"tile.tif";rc("copyto",target["drive"],str(dst),timeout=300)
            a,b=hashes(dst)
            if (dst.stat().st_size,a,b)!=(target["bytes"],target["sha256"],target["drive_md5"]): raise RuntimeError("Herstelhash wijkt af")
            report["restore"]={"status":"PASS","source":target["drive"],"bytes":target["bytes"],"sha256":a}
    except Exception as ex: report["restore"]={"status":"INCONCLUSIVE","error":str(ex)}
    report["free_bytes"]=shutil.disk_usage(ROOT).free
    report["status"]="PASS" if not report["errors"] else "INCONCLUSIVE"
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"_"+uuid.uuid4().hex[:8]
    out=e/f"CC6_MIGRATION_ASSETS_R00_{stamp}.json.gz"
    with gzip.open(out,"xt",encoding="utf-8") as f: json.dump(report,f,ensure_ascii=False)
    print("Rapport:",out,"selectie:",len(report["files"]),"geo:",report["geo_status"],"herstel:",report["restore"]["status"],flush=True)
    try: rc("copyto",str(out),"drive:CC6/evidence/"+out.name,"--immutable",timeout=120)
    except Exception as ex: print("Rapport-upload niet bevestigd; lokaal behouden:",ex,flush=True);return 2
    return 0 if report["status"]=="PASS" else 1
if __name__=="__main__":
    try: sys.exit(main())
    except Exception as ex: print("CC6:",ex,file=sys.stderr,flush=True);sys.exit(1)
