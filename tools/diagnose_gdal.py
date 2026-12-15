#!/usr/bin/env python3
"""Read-only Termux GDAL diagnosis. No install/update/repair or project changes."""
import datetime, gzip, hashlib, json, os, pathlib, re, shutil, subprocess, sys, uuid
ROOT=pathlib.Path("/storage/emulated/0/Documents/CC6")
PREFIX=pathlib.Path(os.environ.get("PREFIX","/data/data/com.termux/files/usr"))
def redact(s):
    s=re.sub(r"(https?://)[^\s/@]+:[^\s/@]+@",r"\1[redacted]@",s)
    s=re.sub(r"(?i)([?&](?:token|key|password|signature|access_token)=)[^\s&]+",r"\1[redacted]",s)
    return s
def cmd(args,t=45):
    try:
        p=subprocess.run(args,capture_output=True,text=True,errors="replace",timeout=t)
        return {"argv":args,"rc":p.returncode,"stdout":redact(p.stdout[-18000:]),"stderr":redact(p.stderr[-18000:])}
    except Exception as e:return {"argv":args,"error":str(e)}
def tail(path):
    try:
        with path.open("rb") as f:
            f.seek(max(0,path.stat().st_size-64000));s=f.read().decode("utf-8","replace")
        # Only relevant package-manager diagnostic lines, no config dumps.
        lines=s.splitlines()
        matches=[i for i,l in enumerate(lines) if re.search(r"gdal|libgdal|dpkg: error|E: |error processing|unmet dependencies|failed to fetch|no space|held broken|error while loading",l,re.I)]
        keep={j for i in matches for j in range(max(0,i-2),min(len(lines),i+3))}
        return {"path":str(path),"lines":redact("\n".join(lines[i] for i in sorted(keep))[-20000:])}
    except OSError as e:return {"path":str(path),"error":str(e)}
def main():
    if not ROOT.is_dir():raise RuntimeError("CC6-map ontbreekt")
    e=ROOT/"evidence";e.mkdir(exist_ok=True)
    print("Alleen-lezen GDAL-diagnose; geen installatie of upgrade.",flush=True)
    probes=[["uname","-m"],["getprop","ro.build.version.release"],["dpkg","--audit"],["apt-cache","policy","gdal","libgdal"],["apt-get","-s","--no-remove","install","--no-install-recommends","gdal"],["gdalinfo","--version"],["ogrinfo","--version"]]
    report={"schema":2,"stage":"gdal-install-diagnosis","script_sha256":hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),"git_ref":os.environ.get("CC6_SCRIPT_REF"),"private_free_bytes":shutil.disk_usage(pathlib.Path.home()).free,"status":"INCONCLUSIVE","prefix":str(PREFIX),"free_bytes":shutil.disk_usage(ROOT).free,"commands":[],"logs":[]}
    for a in probes:
        print("Controle:", " ".join(a),flush=True);report["commands"].append(cmd(a,90))
    for n in ("var/log/apt/term.log","var/log/apt/history.log","var/log/dpkg.log"):
        report["logs"].append(tail(PREFIX/n))
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"_"+uuid.uuid4().hex[:8]
    out=e/f"CC6_GDAL_DIAG_R01_{stamp}.json.gz"
    with gzip.open(out,"xt",encoding="utf-8") as f:json.dump(report,f,ensure_ascii=False)
    print("Rapport:",out,flush=True)
    if not shutil.which("rclone"):print("rclone ontbreekt, lokaal rapport behouden");return 2
    remote="drive:CC6/evidence/"+out.name
    p=cmd(["rclone","copyto",str(out),remote,"--immutable","--contimeout","15s","--timeout","60s","--retries","1"],150)
    if p.get("rc")!=0:print("Upload niet bevestigd:",p.get("stderr",p.get("error")));return 2
    p=cmd(["rclone","lsjson",remote,"--stat","--hash","--contimeout","15s","--timeout","60s","--retries","1"],90)
    try:
        m=json.loads(p["stdout"]);md5=next(v for k,v in m["Hashes"].items() if k.lower()=="md5")
        if p.get("rc")!=0 or m["Size"]!=out.stat().st_size or md5!=hashlib.md5(out.read_bytes()).hexdigest():raise ValueError("Hash wijkt af")
    except Exception as ex:print("Drive-verificatie mislukt:",ex);return 2
    print("Diagnostiek veiliggesteld. GDAL zelf nog niet gevalideerd.",flush=True);return 0
if __name__=="__main__":
    try:sys.exit(main())
    except Exception as e:print("CC6:",e,file=sys.stderr,flush=True);sys.exit(1)
