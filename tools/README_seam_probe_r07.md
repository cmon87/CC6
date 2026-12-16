# R07C seam probe
Fixed CPU seam experiment using the existing verified two kilometre tiles and R06 evidence. No network, native dependency changes, or renderer. Use the existing pinned pilot requirements. This module imports the exact R07A and R07B helper scripts, with a square-context N override for the standalone solver only (not a concurrent worker). Run each case in a fresh process and new output directory.

```
python tools/seam_probe_r07.py --case land --dtm "$DTM_W" "$DTM_E" --dsm "$DSM_W" "$DSM_E" --pand "$PAND_W" "$PAND_E" --water "$WATER_W" "$WATER_E" --report "$R06_REPORT" --out "$OUT_LAND"
python tools/seam_probe_r07.py --case water --dtm "$DTM_W" "$DTM_E" --dsm "$DSM_W" "$DSM_E" --pand "$PAND_W" "$PAND_E" --water "$WATER_W" "$WATER_E" --report "$R06_REPORT" --out "$OUT_WATER"
```

Shared ground solution, independent mesh triangulation, actual exported float32 topology checked. Exact float32 duplicate XYZ weld only, reject distinct collinear faces, verify all triangles and open edges against the source land boundary. Original failure and independent readback evidence in the archive. 60 m context result is local only; no universal halo size, independently solved blocks, roof truth, water heights, UV, rendering, or regional acceptance.
