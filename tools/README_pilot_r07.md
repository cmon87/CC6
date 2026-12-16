# R07A CPU pilot
Source hashes are fixed in pilot_r07.py. Run with the existing DTM, DSM, pand and waterdeel payloads and R02 evidence ZIP from SOURCES.json. Use new output directory. No source download or native dependency change. Exact tested analysis environment: Python 3.13.5; rasterio 1.5.0/GDAL 3.12.1; numpy 2.3.5; scipy 1.17.0; shapely 2.1.2/GEOS 3.13.1; trimesh 4.11.1.

```
python tools/pilot_r07.py --dtm "$DTM" --dsm "$DSM" --pand "$PAND" --waterdeel "$WATER" --r02 "$R02_ZIP" --out "$OUT"
python tools/validate_pilot_r07.py "$OUT" "$DTM" "$OUT/validation.json"
```

This is a fixed pilot, not a regional worker. Ground reconstruction preserves observed land cells and excludes water. DSM medians produce provisional flat envelopes only, not validated roofs. Full BGT footprints retained; boundary footprints and insufficient support deferred. Water triangles are horizontal RD geometry with null elevation. No combined terrain mesh, render, production-height or native acceptance. See SOURCES.json and evidence.
