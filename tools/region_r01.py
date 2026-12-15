#!/usr/bin/env python3
"""CC6 regional raster preparation. Pilot only for writes; central area plan only."""
import argparse, datetime, fcntl, gzip, hashlib, json, os, pathlib, re, shutil, subprocess, sys, time, uuid


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path, algorithm="sha256"):
    h = hashlib.new(algorithm)
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def plan(cfg, bbox):
    x0, y0, x1, y1 = bbox
    a, b, c, d = cfg["central_bbox"]
    require(a <= x0 < x1 <= c and b <= y0 < y1 <= d, "BBox buiten centrale brondekking")
    require(all(type(v) is int for v in bbox), "Gebruik gehele RD meters")
    require(cfg["source_pixel_m"] == 0.05 and cfg["working_pixel_m"] == 0.25 and cfg["max_block_m"] == 500, "Onbekend rasterprofiel")
    blocks = []
    y = y0
    while y < y1:
        yn = min(y1, y + 500, (y // 1000 + 1) * 1000)
        x = x0
        while x < x1:
            xn = min(x1, x + 500, (x // 1000 + 1) * 1000)
            tx, ty = x // 1000 * 1000, y // 1000 * 1000
            blocks.append({"bbox": [x, y, xn, yn], "tile": [tx, ty],
                           "srcwin": [(x-tx)*20, (ty+1000-yn)*20, (xn-x)*20, (yn-y)*20],
                           "size": [(xn-x)*4, (yn-y)*4]})
            x = xn
        y = yn
    return blocks


def read_gate(cfg, root):
    p = root / "evidence" / cfg["pilot_evidence"]
    require(digest(p) == cfg["pilot_evidence_sha256"], "Pilotbewijs hash wijkt af")
    with gzip.open(p, "rt", encoding="utf-8") as f:
        r = json.load(f)
    require(r["status"] == r["environment"] == "PASS" and r["stage"] == "gdal-pilot" and not r["errors"], "Geen geldig GDAL pilotbewijs")
    require(r["git_ref"] == cfg["source_ref"] and r["script_sha256"] == cfg["source_script_sha256"], "Onjuiste scriptidentiteit")
    require(r["pilot_bbox_candidate"] == cfg["pilot_bbox"] and r["expected_count"] == len(r["tiles"]) == 2, "Onjuiste pilotscope")
    require(r["probes"]["raster"] == r["probes"]["vector"] == "PASS" and 0 <= r["probes"]["roundtrip_error_m"] <= 0.1, "Ongeldig raster/vectorbewijs")
    return r


def command(args, timeout=300):
    p = subprocess.run(args, text=True, capture_output=True, timeout=timeout,
                       env={**os.environ, "GDAL_CACHEMAX": "128", "GDAL_NUM_THREADS": "1", "GDAL_PAM_ENABLED": "NO", "LC_ALL": "C"})
    require(p.returncode == 0 and not re.search(r"(?im)^\s*(ERROR|FAILURE)\b", p.stderr), f"{args[0]} rc={p.returncode}: {p.stderr[-3000:]}")
    return p.stdout


def verify_output(path, block):
    j = json.loads(command(["gdalinfo", "-json", "-checksum", str(path)]))
    x, y, xn, yn = block["bbox"]
    require(j["driverShortName"] == "GTiff" and j["size"] == block["size"], "Uitvoerformaat/maat wijkt af")
    gt = j["geoTransform"]
    require(len(gt) == 6 and all(abs(a-b) < 1e-7 for a, b in zip(gt, [x, .25, 0, yn, 0, -.25])), "Uitvoer ligt verkeerd")
    require(re.search(r'(?:ID|AUTHORITY)\s*\[\s*"EPSG"\s*,\s*"?28992"?\s*\]', j["coordinateSystem"]["wkt"]), "Uitvoer CRS wijkt af")
    bands = j["bands"]
    require(len(bands) == 3 and all(b["type"] == "Byte" and type(b.get("checksum")) is int and 0 <= b["checksum"] <= 65535 for b in bands), "Uitvoerbanden ongeldig")
    return {"bytes": path.stat().st_size, "sha256": digest(path), "checksums": [b["checksum"] for b in bands], "geotransform": gt}


def upload(path, remote):
    command(["rclone", "copyto", str(path), remote, "--immutable", "--contimeout", "15s", "--timeout", "60s", "--retries", "1"], 300)
    meta = json.loads(command(["rclone", "lsjson", remote, "--stat", "--hash", "--contimeout", "15s", "--timeout", "60s", "--retries", "1"], 120))
    md5 = next((v for k, v in meta.get("Hashes", {}).items() if k.lower() == "md5"), None)
    require(meta["Size"] == path.stat().st_size and md5 == digest(path, "md5"), "Drive kopie niet geverifieerd")


def run(cfg, root, cfgpath):
    require(os.environ.get("CC6_SCRIPT_REF"), "Vastgepinde Git commit ontbreekt")
    r = read_gate(cfg, root)
    blocks = plan(cfg, cfg["pilot_bbox"])
    require(len(blocks) == 1, "Pilot moet binnen één brontegel liggen")
    block = blocks[0]
    raw_bytes = 6 * block["size"][0] * block["size"][1]
    require(shutil.disk_usage(root).free >= cfg["reserve_bytes"] + 4*raw_bytes + 128*1024*1024, "Opslagbudget onvoldoende")
    version = command(["gdalinfo", "--version"], 30).strip()
    require(version == r["gdal_version"], "GDAL-versie gewijzigd; herbeoordeling nodig")
    require(shutil.which("gdal_translate") and shutil.which("rclone"), "CLI ontbreekt; geen automatische installatie")
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid.uuid4().hex[:8]
    identity = digest(cfgpath)[:16] + "_" + digest(pathlib.Path(__file__))[:16]
    out = root / "derived" / "geodata" / ("R01_" + identity)
    out.mkdir(parents=True, exist_ok=True)
    report = {"schema": 1, "stage": "regional-raster-pilot", "status": "INCONCLUSIVE", "git_ref": os.environ["CC6_SCRIPT_REF"],
              "script_sha256": digest(pathlib.Path(__file__)), "config_sha256": digest(cfgpath), "gdal_version": version,
              "input_evidence_sha256": cfg["pilot_evidence_sha256"], "block": block, "working_pixel_m": cfg["working_pixel_m"], "outputs": [], "errors": []}
    try:
        tx, ty = block["tile"]
        for kind in ("RGB", "CIR"):
            rel = f"geodata/PDOK_2026_ORIGINEEL/{kind}/2026_{tx}_{ty}_{kind}_JPEG_hrl.tif"
            rows = [t for t in r["tiles"] if t["path"] == rel and t["status"] == "PASS"]
            require(len(rows) == 1, "Bron niet gevalideerd: " + rel)
            t = rows[0]; p = root / rel; before = p.stat()
            require(before.st_size == t["bytes"] and before.st_mtime_ns == t["mtime_ns"], "Bronmetadata gewijzigd: " + rel)
            start = time.monotonic(); dest = out / (kind + ".tif")
            pending = out / (kind + ".pending.tif"); receipt = out / (kind + ".json")
            if receipt.exists():
                rec = json.loads(receipt.read_text())
                require(rec["source_sha256_from_gate"] == t["sha256"] and rec["path"] == str(dest.relative_to(root)), "Onjuiste lokale receipt")
                require(dest.exists() != pending.exists(), "Ambigue lokale uitvoer")
                current = dest if dest.exists() else pending
                require(digest(current) == rec["sha256"], "Lokale uitvoer hash wijkt af")
                if current == pending:
                    pending.rename(dest)
                rec["reused"] = True
            else:
                require(not dest.exists() and not pending.exists(), "Onbewezen eerdere uitvoer behouden: " + str(out))
                print("Verwerken", kind, "naar", block["size"], flush=True)
                command(["gdal_translate", "-srcwin", *map(str, block["srcwin"]), "-outsize", *map(str, block["size"]), "-r", "average", "-of", "GTiff", "-co", "TILED=YES", "-co", "COMPRESS=DEFLATE", str(p), str(pending)])
                rec = verify_output(pending, block); after = p.stat()
                require((after.st_size, after.st_mtime_ns) == (before.st_size, before.st_mtime_ns), "Bron gewijzigd tijdens verwerking")
                rec.update({"path": str(dest.relative_to(root)), "source": rel, "source_sha256_from_gate": t["sha256"], "seconds": round(time.monotonic()-start, 3), "reused": False})
                with receipt.open("x", encoding="utf-8") as f:
                    json.dump(rec, f)
                pending.rename(dest)
            upload(dest, "drive:CC6/backup/" + rec["path"])
            rec["backup"] = "PASS"; report["outputs"].append(rec)
            print(kind, "PASS; Drive kopie geverifieerd", flush=True)
            require(shutil.disk_usage(root).free >= cfg["reserve_bytes"], "Opslagreserve onderschreden")
        report["status"] = "PASS"
    except Exception as e:
        report["errors"].append(str(e))
        print("HOLD:", e, flush=True)
    report["free_bytes"] = shutil.disk_usage(root).free
    name = "CC6_REGION_R01_" + stamp + ".json.gz"
    proof = root / "evidence" / name
    with gzip.open(proof, "xt", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False)
    print("Rapport:", proof, "status:", report["status"], flush=True)
    upload(proof, "drive:CC6/evidence/" + name)
    return 0 if report["status"] == "PASS" else 1


def selftest(cfg):
    p = plan(cfg, cfg["pilot_bbox"])
    require(len(p) == 1 and p[0]["srcwin"] == [9740, 8260, 10000, 10000] and p[0]["size"] == [2000, 2000], "Pilot grid")
    p = plan(cfg, cfg["central_bbox"])
    require(len(p) == 196 and sum(b["size"][0]*b["size"][1] for b in p) == 784000000, "Central grid")
    p = plan(cfg, [116900, 484900, 117100, 485100])
    require(len(p) == 4 and len({tuple(b["tile"]) for b in p}) == 4, "Tegelgrenzen")
    try:
        plan(cfg, [112999, 481000, 113001, 481001])
    except ValueError:
        pass
    else:
        raise AssertionError("Buiten brondekking geaccepteerd")
    print("Grid tests: 4/4 PASS")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", required=True, type=pathlib.Path)
    p.add_argument("--root", type=pathlib.Path)
    p.add_argument("--mode", choices=["selftest", "pilot-plan", "central-plan", "pilot-run"], default="pilot-plan")
    a = p.parse_args(); cfg = json.loads(a.config.read_text()); root = a.root or pathlib.Path(cfg["asset_root"])
    print("CC6 Region R01:", a.mode, flush=True)
    if a.mode == "selftest":
        selftest(cfg); return 0
    if a.mode == "pilot-run":
        with (pathlib.Path.home() / ".cc6-migration.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return run(cfg, root, a.config)
    blocks = plan(cfg, cfg["pilot_bbox"] if a.mode == "pilot-plan" else cfg["central_bbox"])
    print(json.dumps({"blocks": len(blocks), "raw_bytes_rgb_cir": 6*sum(b["size"][0]*b["size"][1] for b in blocks), "first": blocks[0], "last": blocks[-1]}, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print("HOLD:", e, file=sys.stderr, flush=True); sys.exit(1)
