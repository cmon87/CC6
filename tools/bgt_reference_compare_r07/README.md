# R07 independent BGT comparison
Read-only CPU analysis. Use original verified R06 payload directory and audit ZIP, independent extract ZIP and receipt JSON. Run in pinned Python 3.13.5 environment with shapely==2.1.2, numpy==2.3.5, lxml==6.1.1; GEOS 3.13.1. No native installation or network request needed. Use a new output directory. Original reference geometries remain unchanged. The combined experimental compare entry point in bgt_compare_r07.py was not completed; its helper functions are used by the separately executed scripts below.

```bash
python ids.py pand "$AUDIT" "$EXTRACT" "$RECEIPT" "$OUT/pand_ids.json"
python ids.py waterdeel "$AUDIT" "$EXTRACT" "$RECEIPT" "$OUT/waterdeel_ids.json"
python metadata.py "$SOURCE_ROOT" "$OUT" "$AUDIT" "$OUT/metadata.json"
python geomcheck.py pand "$SOURCE_ROOT" "$OUT/pand_ids.json" "$EXTRACT" "$OUT/pand_geom.json"
python geomcheck.py waterdeel "$SOURCE_ROOT" "$OUT/waterdeel_ids.json" "$EXTRACT" "$OUT/waterdeel_geom.json"
```
Review exact ID sets, metadata differences, errors, geometry differences and hashes before claiming coverage. Evidence archive and scope in assets/SOURCES.json. This tests same BGT registry via separate delivery; not independent survey, surface elevations or all BGT types.
