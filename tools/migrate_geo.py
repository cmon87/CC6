#!/usr/bin/env python3
"""Stage 1: verify and copy selected orthophotos. Never delete or overwrite source assets."""
import datetime, fcntl, hashlib, json, os, pathlib, shutil, subprocess, sys, tempfile, uuid, gzip

ROOT=pathlib.Path("/storage/emulated/0/Documents/CC6")
SOURCE=pathlib.Path("/storage/emulated/0/Download/Model/bm-2026-ortho")
REMOTE="drive:CC5/BRONDATA/PDOK_2026_ORIGINEEL"
MANIFEST="MANIFEST/RADION_ORTHO_ARCHIEF_R01_20261215T110747796494Z.json"
MANIFEST_SHA="060d3ac4e101340979e518bcba78172deb71a4ffa199d4465ff3b1334c98b6cb"
RESERVE=30_000_000_000
BBOX=[113000,481000,120000,488000]
def rc(*args,timeout=180):
    p=subprocess.run(["rclone",*args,"--contimeout","15s","--timeout","60s","--retries","1"],capture_output=True,timeout=timeout)
    if p.returncode: raise RuntimeError(p.stderr.decode(errors="replace")[-2000:])
    return p.stdout
def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda:f.read(4*1024*1024),b""): h.update(chunk)
    return h.hexdigest()
def main():
    print("CC6 R00: luchtfotomigratie gestart. Geen bronbestanden verwijderen.",flush=True)
    if not ROOT.is_dir(): raise RuntimeError("Documents/CC6 niet toegankelijk")
    if not shutil.which("rclone"): raise RuntimeError("rclone ontbreekt")
    lock=(pathlib.Path.home()/".cc6-migration.lock").open("a")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"_"+uuid.uuid4().hex[:8]
    outdir=ROOT/"evidence";outdir.mkdir(exist_ok=True)
    report={"schema":1,"utc":stamp,"stage":"orthophoto-copy","bbox_rd":BBOX,"epsg":28992,"manifest_sha256":MANIFEST_SHA,"source_preserved":True,"files":[],"errors":[],"status":"INCONCLUSIVE","drive_inventory":{}}
    try:
        raw=rc("cat",REMOTE+"/"+MANIFEST)
        if hashlib.sha256(raw).hexdigest()!=MANIFEST_SHA: raise RuntimeError("Bronmanifest wijkt af; stop")
        m=json.loads(raw)
        rows=[x for x in m["files"] if x["kind"] in ("RGB","CIR") and x["bbox"][0]>=BBOX[0] and x["bbox"][1]>=BBOX[1] and x["bbox"][2]<=BBOX[2] and x["bbox"][3]<=BBOX[3]]
        if len(rows)!=97 or len({x["archive_path"] for x in rows})!=97: raise RuntimeError("Onverwachte tegelselectie")
        expected={(kind,x,y) for kind in ("RGB","CIR") for x in range(BBOX[0],BBOX[2],1000) for y in range(BBOX[1],BBOX[3],1000)}
        actual={(x["kind"],int(x["bbox"][0]),int(x["bbox"][1])) for x in rows}
        missing=sorted(expected-actual)
        if missing!=[("CIR",118000,481000)]: raise RuntimeError("Onverwachte dekking")
        report["missing_tiles"]=missing
        remote=json.loads(rc("lsjson",REMOTE,"--recursive","--files-only","--hash",timeout=240))
        by={}
        for x in remote: by.setdefault(x["Path"],[]).append(x)
        pending=0
        for x in rows:
            a=x["archive_path"]; matches=by.get(a,[])
            if len(matches)!=1: raise RuntimeError("Drive-object ontbreekt of dubbel: "+a)
            remote_md5=next((v for k,v in (matches[0].get("Hashes") or {}).items() if k.lower()=="md5"),None)
            if matches[0]["Size"]!=x["bytes"] or remote_md5!=x["md5"]: raise RuntimeError("Drive-hash/maat ontbreekt of wijkt af: "+a)
            src=SOURCE/x["path"]; dst=ROOT/"geodata"/"PDOK_2026_ORIGINEEL"/a
            if not src.is_file() or src.stat().st_size!=x["bytes"]: raise RuntimeError("Lokale bron ontbreekt of maat wijkt af: "+str(src))
            if dst.exists():
                if not dst.is_file() or dst.stat().st_size!=x["bytes"] or digest(dst)!=x["sha256"]: raise RuntimeError("Bestemmingsconflict: "+str(dst))
            else: pending+=x["bytes"]
        free=shutil.disk_usage(ROOT).free;report["free_before_bytes"]=free;report["copy_bytes_planned"]=pending
        if free-pending<RESERVE: raise RuntimeError("Onvoldoende ruimte: 30 GB reserve zou worden onderschreden")
        print(f"Preflight: 97 Drive-hashes gecontroleerd; {pending:,} bytes te kopieren; 1 CIR-tegel ontbreekt.",flush=True)
        for i,x in enumerate(rows,1):
            a=x["archive_path"];src=SOURCE/x["path"];dst=ROOT/"geodata"/"PDOK_2026_ORIGINEEL"/a
            print(f"[{i}/97] {a}",flush=True)
            if digest(src)!=x["sha256"]: raise RuntimeError("Bron-SHA256 wijkt af: "+str(src))
            dst.parent.mkdir(parents=True,exist_ok=True)
            if not dst.exists():
                if shutil.disk_usage(ROOT).free-x["bytes"]<RESERVE: raise RuntimeError("Vrije ruimte onder reserve")
                fd,tmp=tempfile.mkstemp(prefix=".cc6-part-",dir=dst.parent);os.close(fd);tmp=pathlib.Path(tmp)
                try:
                    shutil.copyfile(src,tmp)
                    if digest(tmp)!=x["sha256"]: raise RuntimeError("Kopie-hash wijkt af: "+str(tmp))
                    if dst.exists(): raise RuntimeError("Bestemming verschenen tijdens kopie")
                    # Single migration lock; never overwrite a pre-existing destination.
                    tmp.rename(dst)
                finally:
                    if tmp.exists(): tmp.unlink()
            if digest(dst)!=x["sha256"]: raise RuntimeError("Bestemmingshash wijkt af: "+str(dst))
            report["files"].append({"path":str(dst.relative_to(ROOT)),"source":str(src),"bytes":x["bytes"],"sha256":x["sha256"],"drive":REMOTE+"/"+a,"drive_md5":x["md5"],"status":"PASS"})
        report["status"]="PASS";report["coverage_status"]="INCONCLUSIVE";report["coverage_note"]="97 tegels overgenomen; volledige 98-tegelset en pixeldecodering nog niet geverifieerd."
    except Exception as e:
        report["errors"].append(str(e));print("Migratie gestopt:",e,flush=True)
    # Independent metadata-only inventory; no downloads of archive contents.
    for folder in ("CC5.1","CC_ARCHIEF/CC5","CC_ARCHIEF/D2_R36_CC51_HANDOFF","Modellen/Earth","Modellen/Natuur"):
        print("Drive inventaris:",folder,flush=True)
        try:
            files=json.loads(rc("lsjson","drive:"+folder,"--recursive","--files-only","--no-modtime","--no-mimetype",timeout=180))
            report["drive_inventory"][folder]={"status":"PASS","files":[{"path":x["Path"],"bytes":x["Size"]} for x in files]}
        except Exception as e: report["drive_inventory"][folder]={"status":"INCONCLUSIVE","error":str(e)}
    report["free_after_bytes"]=shutil.disk_usage(ROOT).free
    out=outdir/f"CC6_MIGRATION_GEO_R00_{stamp}.json.gz"
    with gzip.open(out,"xt",encoding="utf-8") as f: json.dump(report,f,ensure_ascii=False)
    print("Rapport:",out,flush=True)
    try: rc("copyto",str(out),"drive:CC6/evidence/"+out.name,"--immutable",timeout=120)
    except Exception as e:
        print("Rapport-upload niet bevestigd; lokaal behouden:",e,flush=True);return 2
    print("Batchstatus:",report["status"],"geverifieerde tegels:",len(report["files"]),flush=True)
    return 0 if report["status"]=="PASS" else 1
if __name__=="__main__":
    try: sys.exit(main())
    except Exception as e: print("CC6:",e,file=sys.stderr,flush=True);sys.exit(1)
