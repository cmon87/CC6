#!/usr/bin/env python3
"""Read-only project inventory; writes only a new evidence report."""
import argparse, datetime, gzip, json, os, pathlib, shutil, subprocess, sys, tempfile, uuid

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root", action="append", default=[], help="Extra expliciete projectmap")
    p.add_argument("--no-drive", action="store_true")
    args=p.parse_args()
    print("CC6 R00: inventarisatie gestart; geen bronbestanden wijzigen.", flush=True)
    home=pathlib.Path.home()
    shared=pathlib.Path("/storage/emulated/0")
    dest=shared/"Documents"/"CC6"
    if not dest.is_dir():
        raise SystemExit("Documents/CC6 ontbreekt of is niet toegankelijk. Controleer Termux-opslagtoegang.")
    roots=[dest, home/"CC5", home/"CC5.1", home/"CC6", shared/"Download"/"Model"/"bm-2026-ortho"]
    errors=[]
    for parent in (home, shared/"Documents", shared/"Download"):
        try:
            for x in parent.iterdir():
                if x.name.upper().startswith(("CC5","CC6","IMPERATOR","FLAT_LAB","PDOK_RADION","RADION_ORTHO","D2CRASH")):
                    roots.append(x)
        except OSError as e: errors.append({"path":str(parent),"error":str(e)})
    roots += [pathlib.Path(x).expanduser() for x in args.root]
    seen=set(); records=[]; missing=[]; checked=[]
    def record(path):
        try:
            if path.is_symlink(): return
            s=path.stat()
            if path.is_file():
                records.append({"path":str(path),"bytes":s.st_size,"mtime_ns":s.st_mtime_ns})
                if len(records)%5000==0: print(f"{len(records)} bestanden geregistreerd",flush=True)
        except OSError as e: errors.append({"path":str(path),"error":str(e)})
    for raw in roots:
        try: root=raw.resolve(strict=True)
        except OSError: missing.append(str(raw)); continue
        if str(root) in seen: continue
        if any(root.is_relative_to(pathlib.Path(x)) for x in seen if pathlib.Path(x).is_dir()): continue
        seen.add(str(root)); checked.append(str(root))
        print("Scan:",root,flush=True)
        if root.is_file(): record(root); continue
        for directory, dirs, names in os.walk(root,followlinks=False,onerror=lambda e:errors.append({"error":str(e)})):
            dirs[:]=[d for d in dirs if d not in (".git","node_modules","__pycache__") and not (pathlib.Path(directory)/d).is_symlink()]
            for name in names: record(pathlib.Path(directory)/name)
    unique={r["path"]:r for r in records}
    drive={"status":"NOT_RUN"}
    if not args.no_drive and shutil.which("rclone"):
        print("Drive: CC5 inventariseren (metadata, geen downloads)",flush=True)
        try:
            result=subprocess.run(["rclone","lsjson","drive:CC5","--recursive","--files-only","--no-modtime","--no-mimetype","--contimeout","15s","--timeout","60s","--retries","1"],capture_output=True,text=True,timeout=240)
            if result.returncode: drive={"status":"INCONCLUSIVE","error":result.stderr[-3000:]}
            else:
                data=json.loads(result.stdout)
                drive={"status":"PASS","files":[{"path":x["Path"],"bytes":x["Size"]} for x in data]}
        except (OSError,ValueError,subprocess.TimeoutExpired) as e: drive={"status":"INCONCLUSIVE","error":str(e)}
    elif not args.no_drive: drive={"status":"ENV_BLOCKED","error":"rclone niet gevonden"}
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"_"+uuid.uuid4().hex[:8]
    outdir=dest/"evidence";outdir.mkdir(exist_ok=True)
    out=outdir/f"CC6_INVENTORY_R00_{stamp}.json.gz"
    report={"schema":1,"scope":"projectgerichte metadata, geen hashes; geen bewijs van volledige telefooninventaris","utc":stamp,"roots":checked,"missing_roots":missing,"errors":errors,"free_bytes":shutil.disk_usage(dest).free,"local_files":list(unique.values()),"drive":drive}
    with gzip.open(out,"xt",encoding="utf-8") as f: json.dump(report,f,ensure_ascii=False)
    print(f"Lokaal: {len(unique)} bestanden; vrije bytes: {report['free_bytes']}; Drive: {drive['status']}; scanfouten: {len(errors)}",flush=True)
    print("Rapport:",out,flush=True)
    if not args.no_drive and shutil.which("rclone"):
        remote="drive:CC6/evidence/"+out.name
        print("Rapport back-up:",remote,flush=True)
        try:
            subprocess.run(["rclone","copyto",str(out),remote,"--immutable","--contimeout","15s","--timeout","60s","--retries","1"],check=True,timeout=120)
            print("Drive-upload gerapporteerd geslaagd; onafhankelijke hashcontrole nog niet uitgevoerd.",flush=True)
        except (OSError,subprocess.SubprocessError) as e:
            print("Drive-upload niet bevestigd; lokaal rapport behouden:",e,flush=True)
            return 2
    print("Inventarisatie afgerond. Geen migratie of verwijdering uitgevoerd.",flush=True)
    return 0
if __name__=="__main__":
    sys.exit(main())
