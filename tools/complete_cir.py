#!/usr/bin/env python3
"""Complete the missing CIR tile from Extra. No originals deleted."""
import datetime, fcntl, gzip, hashlib, json, os, pathlib, shutil, struct, subprocess, sys, tempfile, uuid, zipfile
ROOT=pathlib.Path("/storage/emulated/0/Documents/CC6")
EXTRA=ROOT.parent.parent/"Download"/"Model"/"Extra"
NAME="2026_118000_481000_CIR_JPEG_hrl.tif"
REL="geodata/PDOK_2026_ORIGINEEL/CIR/"+NAME
BACKUP="drive:CC6/backup/"+REL
RESERVE=30_000_000_000

def hashes(p):
    a=hashlib.sha256();b=hashlib.md5()
    with p.open("rb") as f:
        for buf in iter(lambda:f.read(4*1024*1024),b""): a.update(buf);b.update(buf)
    return a.hexdigest(),b.hexdigest()

def inspect(p):
    size=p.stat().st_size
    with p.open("rb") as f:
        h=f.read(16)
        endian={b"II":"<",b"MM":">"}.get(h[:2])
        if not endian: raise ValueError("Geen TIFF-bytevolgorde")
        magic=struct.unpack_from(endian+"H",h,2)[0]
        if magic==42: off=struct.unpack_from(endian+"I",h,4)[0]; cf="H"; ef="HHI4s"; of="I"; inline=4
        elif magic==43 and h[4:8]==struct.pack(endian+"HH",8,0): off=struct.unpack_from(endian+"Q",h,8)[0];cf="Q";ef="HHQ8s";of="Q";inline=8
        else: raise ValueError("Onbekend TIFF-formaat")
        def unpack(fmt,data): return struct.unpack(endian+fmt,data)
        def readat(at,n):
            if at<0 or n<0 or at+n>size: raise ValueError("TIFF-verwijzing buiten bestand")
            f.seek(at);b=f.read(n)
            if len(b)!=n: raise ValueError("Onvolledige TIFF")
            return b
        n=unpack(cf,readat(off,struct.calcsize(cf)))[0]
        if n>4096: raise ValueError("Onverwacht aantal TIFF-tags")
        es=struct.calcsize(endian+ef); start=off+struct.calcsize(cf)
        tags={}
        wanted={256,257,259,277,284,273,279,322,323,324,325,33550,33922,34735}
        types={3:"H",4:"I",12:"d",16:"Q"}
        for i in range(n):
            tag,typ,count,value=unpack(ef,readat(start+i*es,es))
            if tag not in wanted: continue
            fmt=types.get(typ)
            if not fmt or count>1_000_000: raise ValueError("Onverwacht TIFF-tagtype/aantal "+str(tag))
            length=count*struct.calcsize(endian+fmt)
            data=value[:length] if length<=inline else readat(unpack(of,value)[0],length)
            tags[tag]=unpack(str(count)+fmt,data)
        if tags.get(256)!=(20000,) or tags.get(257)!=(20000,) or tags.get(277)!=(3,) or tags.get(259)!=(7,): raise ValueError("Afmetingen/banden/compressie wijken af")
        scale=tags[33550];tie=tags[33922];keys=tags[34735]
        if len(scale)<2 or any(abs(v-.05)>1e-8 for v in scale[:2]) or len(tie)<6: raise ValueError("Onjuiste pixelschaal/georeferentie")
        if len(keys)<4 or len(keys)<4+keys[3]*4: raise ValueError("Ongeldige GeoKeys")
        kd={keys[i]:keys[i+1:i+4] for i in range(4,4+keys[3]*4,4)}
        if kd.get(3072)!=(0,1,28992): raise ValueError("RD EPSG:28992 niet bevestigd")
        if kd.get(1025,(0,1,1))!=(0,1,1): raise ValueError("PixelIsArea niet bevestigd")
        x=tie[3]-tie[0]*scale[0];y=tie[4]+tie[1]*scale[1]
        if abs(x-118000)>1e-5 or abs(y-482000)>1e-5: raise ValueError("Verkeerde geografische tegel")
        offsets=tags.get(324,tags.get(273,()));counts=tags.get(325,tags.get(279,()))
        if not offsets or len(offsets)!=len(counts) or any(o<=0 or c<=0 or o+c>size for o,c in zip(offsets,counts)): raise ValueError("Ongeldige beeldblokverwijzingen")
        if 324 in tags:
            tw=tags[322][0];th=tags[323][0];planes=3 if tags.get(284)==(2,) else 1
            if tw<=0 or th<=0 or len(offsets)!=((20000+tw-1)//tw)*((20000+th-1)//th)*planes: raise ValueError("Onvolledige tegelblokken")
        return {"width":20000,"height":20000,"bands":3,"epsg":28992,"pixel_m":0.05,"bbox":[118000,481000,119000,482000],"compression":7,"blocks":len(offsets),"scope":"TIFF/GeoTIFF-metadata en bereik van blokken; geen pixeldecodering"}

def rc(*args):
    p=subprocess.run(["rclone",*args,"--contimeout","15s","--timeout","60s","--retries","1"],capture_output=True,timeout=300)
    if p.returncode: raise RuntimeError(p.stderr.decode(errors="replace")[-2000:])
    return p.stdout

def main():
    print("CC6: ontbrekende CIR-tegel zoeken in",EXTRA,flush=True)
    if not ROOT.is_dir() or not EXTRA.is_dir() or not shutil.which("rclone"): raise RuntimeError("CC6, Extra of rclone ontbreekt")
    lock=(pathlib.Path.home()/".cc6-migration.lock").open("a");fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    e=ROOT/"evidence";e.mkdir(exist_ok=True)
    report={"schema":1,"stage":"cir-supplement","status":"INCONCLUSIVE","source_preserved":True,"pixel_decode":"NOT_RUN","errors":[]}
    try:
        dst=ROOT/REL;dst.parent.mkdir(parents=True,exist_ok=True)
        loose=sorted(p for p in EXTRA.rglob("*") if p.is_file() and p.name.casefold()==NAME.casefold() and p.stat().st_size>0)
        archives=sorted(p for p in EXTRA.rglob("*") if p.is_file() and p.suffix.lower()==".zip")
        candidates=[(p,None,p.stat().st_size) for p in loose]
        for p in archives:
            with zipfile.ZipFile(p) as z:
                candidates.extend((p,i.filename,i.file_size) for i in z.infolist() if not i.is_dir() and pathlib.PurePosixPath(i.filename).name.casefold()==NAME.casefold() and i.file_size>0)
        report["candidates"]=[{"file":str(p),"member":m,"bytes":n} for p,m,n in candidates]
        if not candidates: raise RuntimeError("Exacte CIR-tegel niet gevonden; controleer download. ZIP en losse TIFF ondersteund.")
        if len(candidates)>1: raise RuntimeError("Meerdere kandidaten; geen automatische selectie bij ambiguïteit")
        p,member,n=candidates[0]
        if n>1_000_000_000 or shutil.disk_usage(ROOT).free-n<RESERVE: raise RuntimeError("Onverwachte bronmaat of opslagreserve")
        fd,temp=tempfile.mkstemp(prefix=".cc6-cir-",dir=dst.parent);os.close(fd);temp=pathlib.Path(temp)
        try:
            if member:
                with zipfile.ZipFile(p) as z,z.open(member) as src,temp.open("wb") as out: shutil.copyfileobj(src,out,4*1024*1024)
            else: shutil.copyfile(p,temp)
            if temp.stat().st_size!=n: raise RuntimeError("Bronmaat wijkt af")
            meta=inspect(temp);sha,md5=hashes(temp)
            print("GeoTIFF-structuur en RD-coordinaten bevestigd:",meta["bbox"],flush=True)
            if dst.exists():
                if hashes(dst)!=(sha,md5): raise RuntimeError("Bestemmingsconflict")
            else: temp.rename(dst)
            if hashes(dst)!=(sha,md5): raise RuntimeError("Bestemmingshash wijkt af")
            rc("copyto",str(dst),BACKUP,"--immutable")
            item=json.loads(rc("lsjson",BACKUP,"--stat","--hash"))
            remote_md5=next((v for k,v in (item.get("Hashes") or {}).items() if k.lower()=="md5"),None)
            if item.get("Size")!=n or remote_md5!=md5: raise RuntimeError("Drive-back-up niet bevestigd")
            report.update({"status":"PASS","file":{"path":REL,"bytes":n,"sha256":sha,"md5":md5,"backup":BACKUP,"source":str(p),"zip_member":member,"metadata":meta},"coverage_note":"Aanvulling op eerdere 97 tegels; geen nieuwe hashmeting of volledige pixeldecodering van eerdere tegels"})
        finally:
            if temp.exists(): temp.unlink()
    except Exception as ex:
        report["errors"].append(str(ex));print("Gestopt:",ex,flush=True)
    report["free_bytes"]=shutil.disk_usage(ROOT).free
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"_"+uuid.uuid4().hex[:8]
    out=e/f"CC6_CIR_SUPPLEMENT_R00_{stamp}.json.gz"
    with gzip.open(out,"wt",encoding="utf-8") as f: json.dump(report,f,ensure_ascii=False)
    print("Rapport:",out,"status:",report["status"],flush=True)
    try: rc("copyto",str(out),"drive:CC6/evidence/"+out.name,"--immutable")
    except Exception as ex: print("Rapport-upload niet bevestigd; lokaal behouden:",ex,flush=True);return 2
    return 0 if report["status"]=="PASS" else 1
if __name__=="__main__":
    try: sys.exit(main())
    except Exception as ex: print("CC6:",ex,file=sys.stderr,flush=True);sys.exit(1)
