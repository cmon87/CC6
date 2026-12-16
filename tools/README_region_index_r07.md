# R07 regional planning index
Read-only CPU analysis. Use original verified 98 BGT payloads (one file per accepted SHA; no duplicate copies), R06 report, BGT audit and independent reference ZIP from SOURCES.json. Python 3.13.5 and shapely==2.1.2 (GEOS 3.13.1). No acquisition or solver.

```
python tools/region_index_r07.py --root "$BGT_ROOT" --report "$R06_REPORT" --audit "$AUDIT_ZIP" --reference "$REFERENCE_ZIP" --out "$NEW_OUT"
python tools/validate_region_index_r07.py "$NEW_OUT/regional_index.json.gz" "$NEW_OUT/report.json" "$NEW_OUT/validation.json"
```

Full footprint identity and bounds, not clipped geometry or new building meshes. A representative point outside the central region is explicitly deferred, never silently reassigned. 60/100/150 m context tile dependencies and edge contracts are planning only; no universal halo or regional seam acceptance. Distance to RADION is provisional job priority, not final route/LOD. Water references are separate. See evidence and SOURCES; no renderer changes.
