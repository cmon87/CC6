# R07E geographic preview
Use the previously verified three input ZIPs in SOURCES.json. CPU packaging only; no rendering, new geodata or new model work.

```
python tools/package_preview_r07e.py --r02 "$R02_ZIP" --r07a "$R07A_ZIP" --r07b "$R07B_ZIP" --out "$NEW_OUT"
python tools/test_install_preview_r07e.py
```

The runtime receives the exact released ZIP via fixed Drive remote during installation, verifies asset hashes and caches privately. Installed Update Manager R01 handles the four allowlisted files, full server compilation, health/HTML verification, previous release and rollback. Full new server compile, HTTP and native activation were not run in the analysis environment. New pilot defaults to RADION; 7 × 7 km remains a separate view. Water cutouts, 19 deferred buildings, provisional heights and non-winter diagnostic texture are deliberate limitations. Native both-backend test and visual evidence required before acceptance.
