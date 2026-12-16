#!/usr/bin/env python3
"""R07B: clipped land geometry, bounded height support, no water elevation."""
import argparse, hashlib, json, pathlib as P, platform, zipfile
import numpy as np
import rasterio, shapely, scipy, trimesh
from rasterio.io import MemoryFile
from shapely.geometry import shape, box
from scipy.spatial import cKDTree
EXPECTED='0a4aab43f88efe4e74238e178137d430c7e1c0a7f82adcbffae9a07003ee96df'
REF='446d7d4fcd0fccabde293db1a4de7358ac9c774a'
STEP=2.; MAX_SAMPLE=1.5

def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def parts(g):
    if g.geom_type=='Polygon' and not g.is_empty:yield g
    elif hasattr(g,'geoms'):
        for p in g.geoms:yield from parts(p)
def build(land,bounds):
    x0,y0,x1,y1=bounds; x,y=np.meshgrid(np.arange(x0,x1,STEP),np.arange(y0,y1,STEP));x=x.ravel();y=y.ravel()
    cells=shapely.box(x,y,x+STEP,y+STEP);shapely.prepare(land)
    inside=shapely.covers(land,cells);edge=shapely.intersects(land,cells)&~inside
    a=x[inside];b=y[inside];corners=np.stack([np.column_stack([a,b]),np.column_stack([a+STEP,b]),np.column_stack([a+STEP,b+STEP]),np.column_stack([a,b+STEP])],axis=1)
    pieces=[corners[:,[0,1,2],:],corners[:,[0,2,3],:]]; nedge=0; err=0.
    for g in shapely.intersection(cells[edge],land):
        for p in parts(g):
            ts=shapely.constrained_delaunay_triangles(p);u=shapely.union_all(ts.geoms);err+=u.symmetric_difference(p).area+abs(sum(t.area for t in ts.geoms)-u.area)
            for t in ts.geoms:
                if t.area>0:pieces.append(np.asarray(t.exterior.coords)[:3][None,:,:]);nedge+=1
    ts=np.concatenate(pieces,axis=0);v,f=np.unique(np.round(ts.reshape(-1,2),8),axis=0,return_inverse=True)
    return v,f.reshape(-1,3),{'grid_cells':len(cells),'full_land_cells':int(inside.sum()),'boundary_cells':int(edge.sum()),'boundary_triangles':nedge,'local_triangulation_error_m2':err}
def sample(v,ground,tr,land):
    yy,xx=np.where(np.isfinite(ground));xy=np.column_stack([tr.c+(xx+.5)*tr.a,tr.f+(yy+.5)*tr.e]);tree=cKDTree(xy)
    out=np.full(len(v),np.nan);dout=np.full(len(v),np.nan);buf=land.buffer(2e-8);shapely.prepare(buf)
    for i in range(0,len(v),2048):
        q=v[i:i+2048];d,idx=tree.query(q,k=16,distance_upper_bound=MAX_SAMPLE);chosen=np.zeros(len(q),bool)
        for j in range(16):
            good=np.flatnonzero(~chosen&np.isfinite(d[:,j]))
            if not len(good):continue
            segments=shapely.linestrings(np.stack([q[good],xy[idx[good,j]]],axis=1));good=good[shapely.covers(buf,segments)];k=idx[good,j];out[i+good]=ground[yy[k],xx[k]];dout[i+good]=d[good,j];chosen[good]=True
    return out,dout
def verify(v,f,land):
    tri=shapely.polygons(v[f]);areas=shapely.area(tri);need(np.all(areas>0),'degenerate triangle');delta=float(abs(areas.sum()-land.area));need(delta<.001,'planar area')
    # All triangles must be within land except nanometre coordinate rounding.
    buf=land.buffer(2e-8);shapely.prepare(buf);outside=int((~shapely.covers(buf,tri)).sum());need(outside==0,'land coverage')
    e=np.sort(np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]),axis=1);e,c=np.unique(e,axis=0,return_counts=True);need(c.max()<=2,'nonmanifold edge')
    lines=shapely.linestrings(v[e[c==1]]);bad=~shapely.covers(land.boundary.buffer(2e-7),lines)
    return {'land_area_m2':float(land.area),'triangles_area_m2':float(areas.sum()),'area_error_m2':delta,'outside_land_triangles':outside,'boundary_edges':int((c==1).sum()),'unexpected_open_edges':int(bad.sum()),'nonmanifold_edges':int((c>2).sum())}
def main():
    p=argparse.ArgumentParser();p.add_argument('pilot',type=P.Path);p.add_argument('out',type=P.Path);a=p.parse_args();need(sha(a.pilot.read_bytes())==EXPECTED,'pilot ZIP hash');a.out.mkdir(parents=True,exist_ok=False)
    with zipfile.ZipFile(a.pilot) as z:
        need(z.testzip() is None,'ZIP CRC');r=json.loads(z.read('report.json'));need(all(sha(z.read(k))==v['sha256'] for k,v in r['outputs'].items()),'source artifact hashes');bbox=r['bbox_rd'];origin=np.array(r['rd_origin']);
        with MemoryFile(z.read('ground_candidate.tif')) as mf,mf.open() as ds:ground=ds.read(1);tr=ds.transform;need(ds.crs.to_epsg()==28992,'CRS')
        w=json.loads(z.read('water_footprints_rd.json'))
    area=box(*bbox);water=shapely.union_all([shape(f['geometry']).intersection(area) for f in w['features']]);land=area.difference(water);need(land.is_valid,'land polygon validity')
    print('Triangulation',flush=True);v,f,grid=build(land,bbox);print(len(v),len(f),flush=True);geom=verify(v,f,land);print(geom,flush=True)
    print('Land-only height support',flush=True);h,dist=sample(v,ground,tr,land);valid=np.isfinite(h);keep=valid[f].all(axis=1);print('unsupported vertices',int((~valid).sum()),'deferred triangles',int((~keep).sum()),flush=True)
    faces=f[keep];used=np.unique(faces);remap=np.full(len(v),-1,dtype=np.int32);remap[used]=np.arange(len(used));faces=remap[faces];v3=np.column_stack([v[used,0]-origin[0],h[used],origin[1]-v[used,1]]);cross=np.cross(v3[faces[:,1]]-v3[faces[:,0]],v3[faces[:,2]]-v3[faces[:,0]])[:,1];faces[cross<0]=faces[cross<0][:,[0,2,1]];need(np.all(cross!=0),'3D winding');mesh=trimesh.Trimesh(vertices=v3,faces=faces,process=False);out=a.out/'land_shore_candidate.glb';out.write_bytes(mesh.export(file_type='glb'));dec=trimesh.load(out,force='mesh',process=False);need(len(dec.faces)==len(faces) and len(dec.vertices)==len(v3),'GLB readback count');need(np.all(dec.face_normals[:,1]>0),'GLB upward normals');need(np.max(np.abs(dec.vertices-v3))<.0001,'GLB coordinate precision')
    deferred_area=float(shapely.area(shapely.polygons(v[f[~keep]])).sum());np.savez_compressed(a.out/'planar_mesh.npz',rd=v,faces=f,height=h,height_support_m=dist,kept_faces=keep)
    report={'base_ref':REF,'script_sha256':sha(P.Path(__file__).read_bytes()),'pilot_sha256':EXPECTED,'environment':{'python':platform.python_version(),'numpy':np.__version__,'shapely':shapely.__version__,'geos':shapely.geos_version_string,'scipy':scipy.__version__,'rasterio':rasterio.__version__,'trimesh':trimesh.__version__},'criteria':{'step_m':STEP,'max_land_sample_m':MAX_SAMPLE,'planar_area_tolerance_m2':.001,'unexpected_open_edges':0,'glb_position_tolerance_m':.0001},'grid':grid,'geometry':geom,'vertices':len(v),'faces':len(f),'unsupported_vertices':int((~valid).sum()),'deferred_triangles':int((~keep).sum()),'deferred_area_m2':deferred_area,'height_support_distance_m_p50_p95_max':np.quantile(dist[valid],[.5,.95,1]).tolist(),'glb_faces':len(dec.faces),'glb_max_position_delta_m':float(np.max(np.abs(dec.vertices-v3))),'planar_geometry_status':'PASS' if geom['unexpected_open_edges']==0 and grid['local_triangulation_error_m2']<.001 else 'PROJECT_FAIL','height_support_status':'PASS' if keep.all() else 'INCONCLUSIVE','vertical_datum':'INCONCLUSIVE delivered raster lacks vertical CRS','water_height':'INCONCLUSIVE','native':'NOT_RUN','outputs':{p.name:{'sha256':sha(p.read_bytes()),'bytes':p.stat().st_size} for p in a.out.iterdir()}}
    (a.out/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False));print(json.dumps(report,indent=2),flush=True)
if __name__=='__main__':main()
