#!/usr/bin/env python3
"""Offline diagnosis of existing R02 terrain and R03 water; no source writes or GPU claims."""
import argparse, hashlib, io, json, zipfile
import numpy as np
import rasterio
from rasterio.io import MemoryFile
import trimesh

EXPECTED={'terrain':'5206bc5f5bcbbbbce9fa43ed3d0169ef09b5e43805f2d0809c9c9bcdd645d0e4','water':'a9556e9c8f6508e155c4152464ffe467bea3bb192885de6cfebb24f17ddb10ff'}
ORIGIN=(116736.927,484336.787)
def sha(b):return hashlib.sha256(b).hexdigest()
def need(ok,msg):
    if not ok: raise ValueError(msg)
def read_mesh(raw):return trimesh.load(io.BytesIO(raw),file_type='glb',process=False).to_mesh()
def read_raster(raw):
    with MemoryFile(raw) as m:
        with m.open() as d:return d.read(1),d.transform,d.crs.to_epsg()
def interpolate(v,f,x,z):
    # Exact piecewise planar height for R02's verified regular grid and diagonal.
    need(v.shape==(63001,3) and f.shape==(125000,3),'Unexpected terrain grid')
    g=v.reshape(251,251,3);xx=g[0,:,0];zz=g[:,0,2]
    need(np.allclose(g[:,:,0],xx[None,:]) and np.allclose(g[:,:,2],zz[:,None]) and np.allclose(np.diff(xx),2) and np.allclose(np.diff(zz),2),'Nonregular terrain')
    a=(np.arange(250)[:,None]*251+np.arange(250)[None,:]).ravel();expected=np.stack([np.stack([a,a+251,a+1],axis=1),np.stack([a+1,a+251,a+252],axis=1)],axis=1).reshape(-1,3)
    need(np.array_equal(f,expected),'Terrain topology changed')
    u=(x-xx[0])/2;w=(z-zz[0])/2;need(((u>=-1e-5)&(u<=250+1e-5)&(w>=-1e-5)&(w<=250+1e-5)).all(),'Outside terrain')
    i=np.clip(np.floor(u).astype(int),0,249);j=np.clip(np.floor(w).astype(int),0,249);s=np.clip(u-i,0,1);t=np.clip(w-j,0,1)
    A=g[j,i,1];B=g[j,i+1,1];C=g[j+1,i,1];D=g[j+1,i+1,1]
    return np.where(s+t<=1,A+s*(B-A)+t*(C-A),D+(1-s)*(C-D)+(1-t)*(B-D))
def main():
    p=argparse.ArgumentParser();p.add_argument('terrain_zip');p.add_argument('volumes_zip');a=p.parse_args()
    with zipfile.ZipFile(a.terrain_zip) as z: tr=z.read('RADION_terrain_preview.glb'); maskraw=z.read('water_mask.tif'); proxyraw=z.read('water_preview_proxy.tif')
    with zipfile.ZipFile(a.volumes_zip) as z: wr=z.read('water.glb')
    need(sha(tr)==EXPECTED['terrain'] and sha(wr)==EXPECTED['water'],'Asset hash mismatch')
    terrain=read_mesh(tr);water=read_mesh(wr);mask,tf,crs=read_raster(maskraw);proxy,tf2,crs2=read_raster(proxyraw)
    need(crs==crs2==28992 and tf==tf2 and mask.shape==proxy.shape==(1000,1000),'Raster grid mismatch')
    y,x=np.where(mask==1);need(len(y)==59946 and np.isfinite(proxy[y,x]).all(),'Mask count or proxy mismatch')
    X=tf.c+(x+.5)*tf.a-ORIGIN[0]; Z=ORIGIN[1]-(tf.f+(y+.5)*tf.e);h=proxy[y,x].astype(float)+.025
    # Verify actual water face area and vertex height against the proxy levels, not merely the planned offset.
    levels=np.unique(np.round(h,5));need(np.max(np.min(abs(water.vertices[:,1,None]-levels[None,:]),axis=1))<2e-5,'Water heights disagree with proxy')
    need(abs(water.area-len(y)*.25)<.01,'Water mesh area mismatch')
    d=interpolate(terrain.vertices,terrain.faces,X,Z)-h
    q=interpolate(terrain.vertices,terrain.faces,water.vertices[:,0],water.vertices[:,2])-water.vertices[:,1]
    report={'scope':'Static geometry only, not a temporal flicker or material test','asset_sha256':EXPECTED,'raster_sha256':{'water_mask':sha(maskraw),'water_preview_proxy':sha(proxyraw)},'water_mask_cells':len(y),'water_area_m2':float(water.area),'center_samples':{'terrain_above_water':int((d>0).sum()),'terrain_below_water':int((d<0).sum()),'within_1cm':int((abs(d)<=.01).sum()),'within_5cm':int((abs(d)<=.05).sum()),'difference_m_quantiles':np.quantile(d,[0,.05,.5,.95,1]).tolist()},'water_vertices':{'terrain_above':int((q>0).sum()),'within_1cm':int((abs(q)<=.01).sum()),'difference_m_quantiles':np.quantile(q,[0,.05,.5,.95,1]).tolist()},'mixed_sign_water_faces_at_vertices':int(((q.reshape(-1,3).min(1)<0)&(q.reshape(-1,3).max(1)>0)).sum()),'status':'PROJECT_FAIL' if (d>0).any() else 'INCONCLUSIVE','limitations':'Positive differences indicate terrain occlusion at sampled water centers. Mixed signs indicate surface crossings; temporal z-fighting, water level truth and visual acceptance remain untested. Water proxy is not measured level.'}
    print(json.dumps(report,indent=2))
if __name__=='__main__':main()
