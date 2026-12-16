# R07D group worker
CPU candidate, use existing pinned pilot dependencies (including Pillow from rasterio/trimesh environment). Manifest schema: `{r06_report: path, tiles: { "116000_484000": {DTM: {path, receipt}, RGB: {path, receipt}, pand: path, waterdeel: path, DSM: path}}}`. See evidence inputs.json for the executed manifest; replace absolute paths to local verified sources. Run fresh process, new output group directory; existing complete groups are hash-checked and skipped. No automatic source fetching. Failed staging retained. Only square group up to 200 m, 4 m aligned, within central bbox plus context. Ownership is global 100 m grid; not a mesh production partition guarantee for arbitrary smaller groups. Proven group is 200 m, 100 m aligned. No regional scheduler/cross-group edge reconciliation or partially failed group resume. Max RSS criterion checked after work, not a hard memory cap.

```
OPENBLAS_NUM_THREADS=1 python tools/group_worker_r07.py "$MANIFEST" "$OUT" --bbox 116900 484900 117100 485100
python tools/validate_group_r07.py "$OUT" "$VALIDATION_JSON"
OPENBLAS_NUM_THREADS=1 python tools/diagnose_groups.py "$MANIFEST" "$DIAGNOSTIC_JSON"
```

The diagnostic is fixed to the two rejected neighbor groups; DSM is evidence only, not substituted for terrain. Full regional production remains unaccepted. Existing R06C release is unaffected.
