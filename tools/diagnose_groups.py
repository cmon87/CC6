#!/usr/bin/env python3
"""Read-only analysis of rejected R07D groups; DSM is not assigned as ground."""
import argparse,gzip,json,pathlib as P
import numpy as np,rasterio
from scipy import ndimage
from shapely.geometry import box
from rasterio.windows import from_bounds
import group_worker_r07 as w

def dsm(m,b):
 _,sz=w.grid(b,.5);out=np.full(sz,np.nan,np.float32);filled=np.zeros(sz,bool);rec={(r['tile'],r['kind']):r for r in json.load(gzip.open(m['r06_report'],'rt'))['layers']};hashes={}
 for t in w.tiles_for(b):
  p=m['tiles'][t]['DSM'];h=w.sha(p);w.need(h==rec[t,'DSM']['sha256'],'DSM identity');hashes[t]=h;tb=w.tilebox(t);q=box(*tb).intersection(box(*b)).bounds;ix=w.slice_for(b,q,.5)
  with rasterio.open(p) as ds:
   w.need(ds.crs.to_epsg()==28992 and ds.shape==(2000,2000) and tuple(ds.transform)[:6]==(.5,0,tb[0],0,-.5,tb[3]) and ds.count==2,'DSM grid');v,mask=ds.read(window=from_bounds(*q,transform=ds.transform));w.need(np.array_equal(np.isfinite(v),mask==1),'DSM mask')
  w.need(not filled[ix].any(),'DSM overlap');out[ix]=v;filled[ix]=True
 w.need(filled.all(),'DSM coverage');return out,hashes

def diagnose(m,b):
 outer=w.expand(b,150);inputs,objs,_=w.read_inputs(m,outer);d,tr=w.raster(m,outer,'DTM');s,sh=dsm(m,outer);gs=lambda kind:[g for f,g in objs[kind].values() if f['properties']['relatieve_hoogteligging']==0];wm=w.mask(gs('waterdeel'),outer);bm=w.mask(gs('pand'),outer);z=w.solve(d,wm,bm);known=np.isfinite(d)&~wm;dist=ndimage.distance_transform_edt(~known)*.5;u=~wm&~np.isfinite(z);ix=w.slice_for(outer,b,.5);core=u[ix];eligible=(dist<=12)|(bm&(dist<=50));no_support=u&eligible;bad_dist=u&~eligible;labels,n=ndimage.label(core);landlabels,_=ndimage.label(~wm);landids=np.unique(landlabels[ix][core]);isolated=[int(i) for i in landids if not np.any(known&(landlabels==i))];iso=np.isin(landlabels[ix],isolated)&core;components=[]
 for i in range(1,n+1):
  a=labels==i;y,x=np.where(a);sl=dist[ix][a];p=bm[ix][a];v=s[ix][a];fin=v[np.isfinite(v)];components.append({'cells':int(a.sum()),'bbox_rd':[b[0]+x.min()*.5,b[3]-(y.max()+1)*.5,b[0]+(x.max()+1)*.5,b[3]-y.min()*.5],'distance_min_m':float(sl.min()),'distance_max_m':float(sl.max()),'building_cells':int(p.sum()),'isolated_no_dtm_cells':int((a&iso).sum()),'dsm_samples':int(len(fin)),'dsm_quantiles_m':np.quantile(fin,[.1,.5,.9]).tolist() if len(fin) else None})
 return {'bbox_rd':b,'inputs':inputs,'dsm_hashes':sh,'unresolved':int(core.sum()),'distance_limit':int(bad_dist[ix].sum()),'eligible_no_connected_observation':int(no_support[ix].sum()),'isolated_without_dtm':int(iso.sum()),'connected_unresolved':int((core&~iso).sum()),'dsm_supported_unresolved':int((core&np.isfinite(s[ix])).sum()),'components':sorted(components,key=lambda x:-x['cells']),'status':'INCONCLUSIVE','scope':'DSM is diagnostic only; not classified ground or structure height'}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('manifest',type=P.Path);p.add_argument('out',type=P.Path);a=p.parse_args();m=json.loads(a.manifest.read_text());r={'script_sha256':w.sha(__file__),'worker_sha256':w.sha(w.__file__),'groups':{name:diagnose(m,b) for name,b in [('west',(116700,484900,116900,485100)),('east',(117100,484900,117300,485100))]}};w.need(not a.out.exists(),'destination conflict');w.write(a.out,r);print(json.dumps({k:{q:v[q] for q in ['unresolved','isolated_without_dtm','connected_unresolved','dsm_supported_unresolved','components']} for k,v in r['groups'].items()},indent=2))
