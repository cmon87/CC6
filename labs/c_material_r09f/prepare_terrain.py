"""Diagnostic 5m DTM, valid medians only. GDAL host, not phone."""
import sys,json,hashlib
from pathlib import Path
from osgeo import gdal
import numpy as np
p=Path(sys.argv[1]);o=Path(sys.argv[2]);ds=gdal.Open(str(p))
assert ds.GetGeoTransform()==(115500.,.5,0.,484500.,0.,-.5)
a=ds.GetRasterBand(1).ReadAsArray();m=ds.GetRasterBand(2).ReadAsArray()
assert a.shape==m.shape==(500,500)
v=np.isfinite(a)&(m==1)
rows=[]
for y in range(0,500,10):
    row=[]
    for x in range(0,500,10):
        b=a[y:y+10,x:x+10];ok=v[y:y+10,x:x+10]
        row.append(round(float(np.median(b[ok])),3) if ok.any() else None)
    rows.append(row)
data=dict(source_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),origin_rd=[116736.927,484336.787],first_center_rd=[115502.5,484497.5],step_m=5,rows=rows,valid_source_pixels=int(v.sum()),missing_cells=sum(x is None for r in rows for x in r),method='5m block median of finite band1 with band2==1; missing cells omitted; no absolute NAP claim')
o.write_text(json.dumps(data,separators=(',',':'))+'\n')
