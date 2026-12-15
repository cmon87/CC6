#!/usr/bin/env python3
"""Offline AHN5 pilot candidate. Never downloads or modifies original rasters."""
import argparse, hashlib, json, pathlib, platform
import numpy as np
import rasterio
from rasterio.fill import fillnodata
from scipy.ndimage import distance_transform_edt
import scipy

BBOX=(116487,484087,116987,484587)
TRANSFORM=(0.5,0,116487,0,-0.5,484587)
EXPECTED={'DTM':'b92d376e10c4be77698f5a4b8705e5ee296b7a919d951e719986be744785d4db','DSM':'b5c685ad8bcf325a4db0f9f9d91529233e8e27ef1ec5a738b63f81372645b792'}
MAX_DISTANCE_M=10.0
P95_LIMIT_M=0.5
BIAS_LIMIT_M=0.1

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def need(ok,msg):
    if not ok: raise ValueError(msg)

def load(path,kind):
    need(sha(path)==EXPECTED[kind],kind+' source hash mismatch')
    with rasterio.open(path) as ds:
        need(ds.driver=='GTiff' and ds.shape==(1000,1000) and ds.count==2,kind+' format/shape/bands')
        need(ds.dtypes==('float32','float32') and ds.crs.to_epsg()==28992 and tuple(ds.transform)[:6]==TRANSFORM,kind+' grid/type/CRS')
        need(all(np.isnan(n) for n in ds.nodatavals),kind+' nodata')
        a,m=ds.read(); valid=np.isfinite(a)
        need(not np.isinf(a).any() and np.array_equal(m==1,valid) and np.array_equal(np.isnan(m),~valid),kind+' mask mismatch')
        need(valid.any() and a[valid].min()>=-100 and a[valid].max()<=1000,kind+' height range')
        return a,valid,ds.profile.copy()

def interpolate(a,valid):
    distance=distance_transform_edt(~valid)*0.5
    filled=fillnodata(a.copy(),mask=valid.astype('uint8'),max_search_distance=MAX_DISTANCE_M/0.5,smoothing_iterations=0)
    derived=(~valid)&(distance<=MAX_DISTANCE_M)&np.isfinite(filled)
    out=np.full(a.shape,np.nan,dtype='float32');out[valid]=a[valid];out[derived]=filled[derived]
    mask=np.zeros(a.shape,dtype='uint8');mask[valid]=1;mask[derived]=2
    need(np.array_equal(out[valid],a[valid]),'Measured heights altered')
    need(np.array_equal(np.isfinite(out),mask!=0),'Output validity mismatch')
    return out,mask,distance

def holdout(a,valid):
    rng=np.random.default_rng(20261215); results=[]
    for size in (8,16,32):
        hidden=np.zeros(valid.shape,dtype=bool);blocks=0
        for _ in range(10000):
            y,x=rng.integers(24,1000-size-24,size=2); sl=np.s_[y:y+size,x:x+size]
            if valid[sl].all() and not hidden[y-24:y+size+24,x-24:x+size+24].any():
                hidden[sl]=True;blocks+=1
                if blocks==25: break
        need(blocks==25,'Insufficient holdout blocks')
        train=valid&~hidden; inp=a.copy();inp[hidden]=np.nan
        pred,mask,_=interpolate(inp,train); ok=hidden&(mask==2);err=pred[ok]-a[ok]
        need(err.size>0,'No holdout predictions')
        p95=float(np.quantile(np.abs(err),0.95));bias=float(err.mean());coverage=float(ok.sum()/hidden.sum())
        results.append({'block_m':size*.5,'blocks':blocks,'hidden':int(hidden.sum()),'predicted':int(ok.sum()),'coverage':coverage,'mae_m':float(np.abs(err).mean()),'rmse_m':float(np.sqrt(np.mean(err**2))),'p95_abs_m':p95,'bias_m':bias,'gate':'PASS' if coverage==1 and p95<=P95_LIMIT_M and abs(bias)<=BIAS_LIMIT_M else 'PROJECT_FAIL'})
    return results

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--dtm',type=pathlib.Path,required=True);ap.add_argument('--dsm',type=pathlib.Path,required=True);ap.add_argument('--out',type=pathlib.Path,required=True);args=ap.parse_args()
    print('AHN pilot: validate existing sources',flush=True)
    a,v,profile=load(args.dtm,'DTM');dsm,dv,_=load(args.dsm,'DSM')
    print('AHN pilot: spatial holdout',flush=True);tests=holdout(a,v)
    print('AHN pilot: bounded reconstruction',flush=True);out,mask,dist=interpolate(a,v)
    args.out.mkdir(parents=True,exist_ok=False)
    paths={}
    for name,data,nodata in [('terrain_candidate',out,np.nan),('terrain_provenance',mask,0),('terrain_distance_m',dist.astype('float32'),None)]:
        p=args.out/(name+'.tif');pr=dict(profile);pr.update(count=1,dtype=str(data.dtype),nodata=nodata,compress='deflate',tiled=True,blockxsize=256,blockysize=256)
        with rasterio.open(p,'w',**pr) as ds: ds.write(data,1)
        with rasterio.open(p) as ds:
            need(ds.crs.to_epsg()==28992 and tuple(ds.transform)[:6]==TRANSFORM and np.array_equal(ds.read(1),data,equal_nan=True),'Output readback mismatch')
        paths[name]={'file':p.name,'sha256':sha(p),'bytes':p.stat().st_size}
    report={'schema':1,'stage':'AHN5 terrain candidate R01','parent_git_ref':'6bb481b557a8a7b4c6053681e547a425fe6338bf','script_sha256':sha(pathlib.Path(__file__)),'environment':{'python':platform.python_version(),'rasterio':rasterio.__version__,'gdal':rasterio.__gdal_version__,'numpy':np.__version__,'scipy':scipy.__version__},'source_sha256':EXPECTED,'bbox_rd':BBOX,'pixel_m':.5,'source_validator':'PASS','dsm_valid':int(dv.sum()),'measured':int((mask==1).sum()),'provisional':int((mask==2).sum()),'unresolved':int((mask==0).sum()),'max_missing_distance_m':float(dist.max()),'max_distance_m':MAX_DISTANCE_M,'holdout_criteria':{'p95_abs_m':P95_LIMIT_M,'abs_bias_m':BIAS_LIMIT_M,'coverage':1},'holdout':tests,'mask_codes':{'0':'unresolved','1':'measured DTM','2':'provisional interpolation, not verified against water/building masks'},'output_readback':'PASS','outputs':paths,'water_building_constraints':'NOT_RUN','vertical_provenance':'INCONCLUSIVE','native':'NOT_RUN','production':'INCONCLUSIVE','attribution':'Actueel Hoogtebestand Nederland (AHN)'}
    (args.out/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps(report,indent=2),flush=True)

if __name__=='__main__': main()
