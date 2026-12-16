#!/usr/bin/env python3
"""Compare flat and robust planar DSM predictors with spatial block holdout; no roof accuracy claim."""
import argparse, hashlib, json, pathlib as P, zipfile, platform
import numpy as np, rasterio, shapely
from rasterio.features import rasterize
from rasterio.windows import from_bounds
from shapely.geometry import shape,box
EXPECTED='0a4aab43f88efe4e74238e178137d430c7e1c0a7f82adcbffae9a07003ee96df'
DSM='891278db411cd1f5e9b1af144b6d82ebb8d9c2b5426eb5789b96e3d2b65780d3'
BASE='446d7d4fcd0fccabde293db1a4de7358ac9c774a'
CRITERIA={'inset_m':.5,'spatial_block_m':2.,'folds':4,'min_cells':32,'min_blocks':8,'min_train_cells':16,'min_test_cells':4,'min_dsm_coverage':.7,'p95_max_m':.5,'min_plane_improvement':.2,'max_plane_slope':1.0,'min_plane_slope':.05}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(p):return hashlib.sha256(P.Path(p).read_bytes()).hexdigest()
def plane(A,z):
    # Iteratively reweighted least squares, Huber weights based on MAD; no extrapolated roof mesh.
    b,_,rank,_=np.linalg.lstsq(A,z,rcond=None);need(rank==3,'plane rank')
    for _ in range(8):
        d=z-A@b;s=max(.05,1.4826*np.median(np.abs(d-np.median(d))));w=np.sqrt(np.minimum(1,1.345*s/np.maximum(np.abs(d),1e-10)));b,_,rank,_=np.linalg.lstsq(A*w[:,None],z*w,rcond=None);need(rank==3,'plane rank')
    return b
def check(g,arr,tr,idx):
    q={'id':idx,'classification':'INCONCLUSIVE'};inner=g.buffer(-.5)
    if inner.is_empty:return dict(q,reason='empty inset')
    mask=rasterize([(inner,1)],out_shape=arr.shape,transform=tr).astype(bool);yy,xx=np.where(mask&np.isfinite(arr));n=len(xx);z=arr[yy,xx].astype(float);coverage=n/max(1,int(mask.sum()));q.update(samples=n,coverage=coverage)
    if n<32 or coverage<.7:return dict(q,reason='insufficient observed DSM')
    x=tr.c+(xx+.5)*tr.a;y=tr.f+(yy+.5)*tr.e;bx=np.floor(x/2).astype(int);by=np.floor(y/2).astype(int);blocks=np.unique(np.column_stack([bx,by]),axis=0);q['blocks']=len(blocks)
    if len(blocks)<8:return dict(q,reason='insufficient spatial blocks')
    # Whole 2 m blocks are held out; deterministic 4-colour assignment.
    folds=(bx%2)+2*(by%2);A=np.column_stack([np.ones(n),x-x.mean(),y-y.mean()]);ef=[];ep=[];sl=[]
    for k in range(4):
        test=folds==k;train=~test
        if test.sum()<4 or train.sum()<16:return dict(q,reason='insufficient fold support')
        try:b=plane(A[train],z[train])
        except ValueError:return dict(q,reason='plane rank')
        ef.extend(np.abs(z[test]-np.median(z[train])));ep.extend(np.abs(z[test]-A[test]@b));sl.append(float(np.linalg.norm(b[1:])))
    f,p=map(float,[np.quantile(ef,.95),np.quantile(ep,.95)]);b=plane(A,z);s=float(np.linalg.norm(b[1:]));q.update(flat_p95_m=f,plane_p95_m=p,flat_mae_m=float(np.mean(ef)),plane_mae_m=float(np.mean(ep)),plane_slope=s,fold_slopes=sl)
    if p<=.5 and p<=.8*f and .05<=s<=1 and max(sl)<=1:q['classification']='PLANAR_CANDIDATE'
    elif f<=.5:q['classification']='FLAT_CANDIDATE'
    else:q['classification']='COMPLEX_OR_NOISY'
    return q
def main():
    p=argparse.ArgumentParser();p.add_argument('pilot',type=P.Path);p.add_argument('dsm',type=P.Path);p.add_argument('out',type=P.Path);a=p.parse_args();need(sha(a.pilot)==EXPECTED and sha(a.dsm)==DSM,'source hash')
    with zipfile.ZipFile(a.pilot) as z:r=json.loads(z.read('report.json'));features=json.loads(z.read('building_footprints_rd.json'))['features']
    area=box(*r['bbox_rd']);
    with rasterio.open(a.dsm) as d:
        need(d.crs.to_epsg()==28992 and d.count==2,'source grid');w=from_bounds(*r['bbox_rd'],transform=d.transform);arr,mask=d.read(window=w);tr=d.window_transform(w);need(np.array_equal(np.isfinite(arr),mask==1),'DSM mask')
    rows=[]
    for f in features:
        g=shape(f['geometry']);i=f['properties']['id'];rows.append(check(g,arr,tr,i) if area.covers(g) else {'id':i,'classification':'INCONCLUSIVE','reason':'boundary footprint'})
    classes={k:sum(v['classification']==k for v in rows) for k in ('PLANAR_CANDIDATE','FLAT_CANDIDATE','COMPLEX_OR_NOISY','INCONCLUSIVE')};valid=[v for v in rows if 'flat_p95_m' in v];need(sum(classes.values())==194 and len({v['id'] for v in rows})==194,'ID coverage')
    result={'base_ref':BASE,'script_sha256':sha(__file__),'inputs':{'pilot':EXPECTED,'dsm':DSM},'environment':{'python':platform.python_version(),'numpy':np.__version__,'rasterio':rasterio.__version__,'shapely':shapely.__version__},'criteria':CRITERIA,'classification':classes,'tested':len(valid),'scope':'DSM predictive consistency only, not independently validated roof geometry. No geometry modification. Complex or insufficient support remains explicit.','status':'PASS diagnostic','actual_roof_accuracy':'INCONCLUSIVE','rows':rows};
    with a.out.open('x') as out:json.dump(result,out,indent=2,allow_nan=False)
    print(classes,'tested',len(valid))
if __name__=='__main__':main()
