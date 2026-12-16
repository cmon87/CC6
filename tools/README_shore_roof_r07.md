# R07B shore mesh and roof diagnostic
CPU-only fixed pilot, exact input hashes in scripts. Use existing tools/requirements_pilot_r07.txt and recorded Python 3.13.5 environment. New output path; no network or renderer change.

```
python tools/shore_mesh_r07.py "$R07A_ZIP" "$OUT"
python tools/validate_shore_r07.py "$R07A_ZIP" "$OUT/land_shore_candidate.glb" "$OUT/validation_r07b.json"
python tools/roof_probe_r07.py "$R07A_ZIP" "$DSM" "$OUT/roof_probe.json"
```

Land mesh is clipped to BGT water union, no invented water elevation, nearest valid ground support along a land-only segment. No UV or texture. Roof diagnostic compares flat versus robust planar DSM predictions by spatial holdout; no actual roof geometry change or independent height truth. Not a regional worker or native acceptance. See SOURCES and evidence.
