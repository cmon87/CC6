#!/usr/bin/env python3
"""Bounded R07C two-tile CPU seam probe; no source requests, no render."""
import argparse,gzip,hashlib,json,pathlib as P,platform
import numpy as np,rasterio,shapely,scipy,trimesh
from rasterio.windows import from_bounds
from rasterio.transform import from_origin
from rasterio.features import rasterize
from shapely.geometry import box,shape,LineString
import pilot_r07 as pilot
import shore_mesh_r07 as shore
BASE='0f86f0b9280629d5fe1b1a3477e3a6114fbcd1cc'
REPORT='4fdc9bade1d02b5aa33fce828301e9957d2316fa4c57802f9c3764f799eab2c4'
DTM=['9f7598ec341188367c001448cdf2eb76c263ab66d3e6b9538b8348240b3233bc','9ccce1d58ad0c3655a3a2474b0a70826c920f20039f4fcd82cdd127c8fb2a682']
TILES=[(116000,484000,117000,485000),(117000,484000,118000,485000)]
CORE=(116900,484250,117100,484450);SEAM=117000;HALOS=(60,100);ORIGIN=np.array([116736.927,484336.787])
def need(ok,msg):
 if not ok:raise ValueError(msg)
def sha(p):return hashlib.sha256(P.Path(p).read_bytes()).hexdigest()
def expand(b,h):return (b[0]-h,b[1]-h,b[2]+h,b[3]+h)
def sl(o,b):return np.s_[int(2*(o[3]-b[3])):int(2*(o[3]-b[1])),int(2*(b[0]-o[0])):int(2*(b[2]-o[0]))]
def grid(b):return from_origin(b[0],b[3],.5,.5),(int(2*(b[3]-b[1])),int(2*(b[2]-b[0])))
def raster(paths,b,hashes):
 tr,sz=grid(b);out=np.full(sz,np.nan,np.float32);filled=np.zeros(sz,bool)
 for p,t,h in zip(paths,TILES,hashes):
  need(sha(p)==h,'raster hash');q=box(*b).intersection(box(*t)).bounds
  with rasterio.open(p) as ds:
   need(ds.crs.to_epsg()==28992 and ds.count==2 and ds.shape==(2000,2000) and tuple(ds.transform)[:6]==(.5,0,t[0],0,-.5,t[3]),'raster grid');v,m=ds.read(window=from_bounds(*q,transform=ds.transform));need(np.array_equal(np.isfinite(v),m==1),'raster mask')
  ix=sl(b,q);need(not filled[ix].any(),'raster overlap');out[ix]=v;filled[ix]=True
 need(filled.all(),'raster coverage');return out,tr

def vectors(paths,kind,records,b):
 seen={};dup=0;area=box(*b)
 for p,t in zip(paths,TILES):
  need(sha(p)==records[(f'{t[0]}_{t[1]}',kind)]['sha256'],'BGT hash');d=json.load(gzip.open(p,'rt'));need(d['bbox_rd']==list(t) and d['kind']==kind,'BGT grid')
  for f in d['features']:
   q=f['properties']
   if not(q['eind_registratie'] is None and q['termination_date'] is None and q['status']=='bestaand' and q['plus_status'] in (None,'bestaand')):continue
   g=shape(f['geometry'])
   if not g.intersects(area) or g.intersection(area).area==0:continue
   k=q['lokaal_id'];need(g.is_valid,'BGT validity')
   if k in seen:need(f==seen[k][0],'version conflict');dup+=1
   else:seen[k]=(f,g)
 return seen,dup

def mask(gs,b):
 tr,sz=grid(b);return rasterize([(g,1) for g in gs],out_shape=sz,transform=tr).astype(bool) if gs else np.zeros(sz,bool)
def solve(d,w,b):
 need(d.shape[0]==d.shape[1],'square pilot');pilot.N=d.shape[0];return pilot.solve(d,w,b)[0]
def export_mesh(v,f,h,g,out):
 # GLB uses float32 positions: weld only exactly identical exported coordinates.
 # No geometry source snapping, no dropping distinct collinear triangles.
 raw=np.column_stack([v[:,0]-ORIGIN[0],h,ORIGIN[1]-v[:,1]])
 q=raw.astype(np.float32).astype(np.float64);need(np.max(np.abs(q-raw))<.0001,'float32 error');v3,ix=np.unique(q,axis=0,return_inverse=True);faces=ix[f];collapsed=(faces[:,0]==faces[:,1])|(faces[:,0]==faces[:,2])|(faces[:,1]==faces[:,2]);faces=faces[~collapsed]
 cross=np.cross(v3[faces[:,1]]-v3[faces[:,0]],v3[faces[:,2]]-v3[faces[:,0]])[:,1];need(np.all(cross!=0),'distinct collinear triangle after quantization');faces[cross<0]=faces[cross<0][:,[0,2,1]]
 mesh=trimesh.Trimesh(vertices=v3,faces=faces,process=False);out.write_bytes(mesh.export(file_type='glb'));dec=trimesh.load(out,force='mesh',process=False);need(np.array_equal(dec.vertices,v3) and np.array_equal(dec.faces,faces) and np.all(dec.face_normals[:,1]>0),'GLB readback')
 # Validate actual float32 geometry, not only pre-export doubles.
 rd=np.column_stack([dec.vertices[:,0]+ORIGIN[0],ORIGIN[1]-dec.vertices[:,2]]);tri=shapely.polygons(rd[dec.faces]);areas=shapely.area(tri);tol=3e-5;buf=g.buffer(tol);shapely.prepare(buf);need(np.all(areas>0) and shapely.covers(buf,tri).all(),'export triangle coverage');area_error=abs(float(areas.sum())-g.area);need(area_error<=.01,'export area error')
 e=np.sort(np.concatenate([faces[:,[0,1]],faces[:,[1,2]],faces[:,[2,0]]]),axis=1);e,c=np.unique(e,axis=0,return_counts=True);need(c.max()<=2,'export nonmanifold');boundary=e[c==1];lines=shapely.linestrings(rd[boundary]);need(shapely.covers(g.boundary.buffer(tol),lines).all(),'export unexpected open edges')
 sx=float(np.float32(SEAM-ORIGIN[0]));edge=boundary[np.all(dec.vertices[boundary,0]==sx,axis=1)];segments=sorted(map(tuple,np.sort(dec.vertices[edge,2],axis=1)));on=dec.vertices[:,0]==sx;keys={float(z):tuple(p) for z,p in zip(dec.vertices[on,2],dec.vertices[on])};need(len(keys)==int(on.sum()),'duplicate seam horizontal position')
 return keys,segments,{'vertices':len(dec.vertices),'faces':len(dec.faces),'collapsed_triangles':int(collapsed.sum()),'welded_vertices':len(v)-len(dec.vertices),'max_position_delta_m':float(np.max(np.abs(q-raw))),'export_area_error_m2':area_error,'export_outside_triangles':0,'export_unexpected_open_edges':0,'export_nonmanifold_edges':0,'export_geometry_tolerance_m':tol}
def main():
 global CORE
 p=argparse.ArgumentParser();[p.add_argument('--'+k,nargs=2,type=P.Path,required=True) for k in ('dtm','dsm','pand','water')];p.add_argument('--report',type=P.Path,required=True);p.add_argument('--out',type=P.Path,required=True);p.add_argument('--case',choices=('land','water'),default='land');a=p.parse_args();CORE=(116900,484400,117100,484600) if a.case=='water' else CORE;need(sha(a.report)==REPORT,'report hash');r=json.load(gzip.open(a.report,'rt'));rec={(x['tile'],x['kind']):x for x in r['layers']};a.out.mkdir(parents=True,exist_ok=False)
 outer=expand(CORE,100);d,tr=raster(a.dtm,outer,DTM);s,_=raster(a.dsm,outer,[rec[(f'{t[0]}_{t[1]}','DSM')]['sha256'] for t in TILES]);b,bd=vectors(a.pand,'pand',rec,outer);w,wd=vectors(a.water,'waterdeel',rec,outer)
 b0=[g for f,g in b.values() if f['properties']['relatieve_hoogteligging']==0];w0=[g for f,g in w.values() if f['properties']['relatieve_hoogteligging']==0];bm=mask(b0,outer);wm=mask(w0,outer);need(not(bm&wm).any(),'same-level raster overlap')
 print('100 m halo',flush=True);master=solve(d,wm,bm);small=expand(CORE,60);ix=sl(outer,small);print('60 m halo',flush=True);alt=solve(d[ix],wm[ix],bm[ix])[sl(small,CORE)];ref=master[sl(outer,CORE)];valid=np.isfinite(ref)&np.isfinite(alt);delta=np.abs(ref[valid]-alt[valid]);metrics={'common_finite_cells':int(valid.sum()),'validity_mismatches':int(np.count_nonzero(np.isfinite(ref)!=np.isfinite(alt))),'p95_abs_m':float(np.quantile(delta,.95)),'max_abs_m':float(delta.max()),'unresolved_core_land':int((~wm[sl(outer,CORE)]&~np.isfinite(ref)).sum())}
 print('halo',metrics,flush=True);wu=shapely.union_all(w0);land=box(*outer).difference(wu);cores=[(CORE[0],CORE[1],SEAM,CORE[3]),(SEAM,CORE[1],CORE[2],CORE[3])];segs=[];hv=[];stats=[]
 for i,c in enumerate(cores):
  print('Core',i,flush=True);g=box(*c).difference(wu);v,f,_=shore.build(g,c);geo=shore.verify(v,f,g);h,dist=shore.sample(v,master,tr,land);need(np.isfinite(h).all(),'unsupported mesh vertex');need(geo['unexpected_open_edges']==0,'unexpected open edges');keys,segments,es=export_mesh(v,f,h,g,a.out/f'land_{i}.glb');hv.append(keys);segs.append(segments);stats.append({**es,'seam_segments':len(segments),'max_support_m':float(dist.max()),'geometry':geo})
 common=sorted(set(hv[0])&set(hv[1]));need(common,'no seam vertices');maxz=max(abs(hv[0][y][1]-hv[1][y][1]) for y in common);maxglb=max(float(np.max(np.abs(np.array(hv[0][y])-np.array(hv[1][y])))) for y in common);seam={'shared_vertices':len(common),'west_only_vertices':len(set(hv[0])-set(hv[1])),'east_only_vertices':len(set(hv[1])-set(hv[0])),'segment_sets_equal':segs[0]==segs[1],'max_height_delta_m':maxz,'max_glb_xyz_delta_m':maxglb}

 cross=[];line=LineString([(SEAM,CORE[1]),(SEAM,CORE[3])]);corepoly=box(*CORE)
 for ident,(f,g) in b.items():
  if g.bounds[0]<SEAM<g.bounds[2] and g.intersects(line) and g.intersection(corepoly).area>0:
   inside=g.buffer(-.5);interior=mask([inside],outer) if not inside.is_empty else np.zeros(d.shape,bool);n=int(interior.sum());v=s[interior&np.isfinite(s)];cross.append({'id':ident,'owner':'west' if g.representative_point().x<SEAM else 'east','full_footprint_within_halo':bool(box(*outer).covers(g)),'height_status':'CANDIDATE' if box(*outer).covers(g) else 'DEFERRED_PARTIAL_FOOTPRINT','surface_samples':len(v),'surface_coverage':len(v)/n if n else 0,'dsm_sample_median_m':float(np.median(v)) if len(v) else None})
 out={'base_ref':BASE,'script_sha256':sha(__file__),'helper_sha256':{'pilot':sha(pilot.__file__),'shore':sha(shore.__file__)},'environment':{'python':platform.python_version(),'numpy':np.__version__,'scipy':scipy.__version__,'shapely':shapely.__version__,'geos':shapely.geos_version_string,'rasterio':rasterio.__version__,'trimesh':trimesh.__version__},'core_bbox_rd':CORE,'outer_bbox_rd':outer,'halos_m':HALOS,'criteria':{'validity_mismatch':0,'halo_p95_m':.02,'halo_max_m':.1,'seam_vertex_sets_equal':True,'seam_segments_equal':True,'seam_height_max_m':1e-6,'seam_glb_max_m':1e-5,'source_values_unchanged':True},'inputs':{k:[sha(p) for p in getattr(a,k)] for k in ('dtm','dsm','pand','water')},'report_sha256':REPORT,'halo_comparison':metrics,'halo_status':'PASS' if metrics['p95_abs_m']<=.02 and metrics['max_abs_m']<=.1 and metrics['validity_mismatches']==0 and metrics['unresolved_core_land']==0 else 'INCONCLUSIVE','vectors':{'pand_unique':len(b),'water_unique':len(w),'pand_duplicates':bd,'water_duplicates':wd,'cross_seam_pand':len(cross),'cross_seam_support':cross},'mesh':stats,'seam':seam,'seam_status':'PASS' if seam['segment_sets_equal'] and seam['west_only_vertices']==seam['east_only_vertices']==0 and maxz<=1e-6 and maxglb<=1e-5 else 'PROJECT_FAIL','scope':'one shared solve, two independently triangulated 100 x 200 m cores; not independently solved production blocks or regional seam proof; no water height, roof truth, UV or native test','outputs':{p.name:sha(p) for p in a.out.iterdir()}}
 (a.out/'report.json').write_text(json.dumps(out,indent=2,allow_nan=False));print(json.dumps({k:out[k] for k in ('halo_comparison','halo_status','seam','seam_status','vectors','mesh')},indent=2))
if __name__=='__main__':main()
