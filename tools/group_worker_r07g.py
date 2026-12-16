#!/usr/bin/env python3
"""Bounded offline terrain group candidate. Shared height solve, exact four-core contracts, no water elevation or GPU test."""
import argparse, gzip, hashlib, io, json, os, pathlib as P, platform, resource, sys, tempfile, time
import numpy as np, rasterio, shapely, scipy, trimesh
from rasterio.windows import from_bounds
from rasterio.transform import from_origin
from rasterio.features import rasterize
from shapely.geometry import box, shape
from PIL import Image
import pilot_r07 as pilot
import shore_mesh_r07 as shore
import region_geometry_r07g as geometry
BASE='44e10449cf0a04bd66936b632ca5ffac2798b1a7'
REPORT='4fdc9bade1d02b5aa33fce828301e9957d2316fa4c57802f9c3764f799eab2c4'
HELPERS={'pilot_r07':'7715fd243ee56e219238bf59ef498bde29372e0f60009560c0f7c75b4c9a0577','shore_mesh_r07':'550b1201be595f304952ca64b194d79b0d1ea2a7627556f84f15dd1949ed5967'}
HELPERS['region_geometry_r07g']='b5dda2f741168a315429c3e377c872a26b351fdbe6496fa983af8b589e2daffe'
ORIGIN=np.array([116736.927,484336.787]); LIMITS={'max_group_m':200,'halos_m':[60,100,150],'max_context_m':500,'max_rss_mib':1024,'p95_m':.02,'max_m':.1,'max_position_error_m':.0001,'geometry_tolerance_m':.00006,'area_error_m2':.02,'uv_error':1e-6,'max_ground_sample_m':1.5}
def need(ok,msg):
 if not ok: raise ValueError(msg)
def sha(p):
 with P.Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def write(p,x):P.Path(p).write_bytes(canon(x)+b'\n')
def expand(b,h):return tuple(x+(-h if i<2 else h) for i,x in enumerate(b))
def slice_for(b,c,step):return np.s_[round((b[3]-c[3])/step):round((b[3]-c[1])/step),round((c[0]-b[0])/step):round((c[2]-b[0])/step)]
def grid(b,step):return from_origin(b[0],b[3],step,step),(round((b[3]-b[1])/step),round((b[2]-b[0])/step))
def tilebox(k):x,y=map(int,k.split('_'));return (x,y,x+1000,y+1000)
def tiles_for(b):
 return [f'{x}_{y}' for x in range(b[0]//1000*1000,(b[2]-1)//1000*1000+1,1000) for y in range(b[1]//1000*1000,(b[3]-1)//1000*1000+1,1000)]
def read_inputs(m,b):
 need(sha(m['r06_report'])==REPORT,'R06 report hash');r=json.load(gzip.open(m['r06_report'],'rt'));rows={(x['tile'],x['kind']):x for x in r['layers']};inputs={};objects={'pand':{},'waterdeel':{}};duplicates={'pand':0,'waterdeel':0};area=box(*b)
 for t in tiles_for(b):
  q=m['tiles'][t];tb=tilebox(t);inputs[t]={}
  for kind in ('DTM','RGB'):
   v=q[kind];rec=json.loads(P.Path(v['receipt']).read_text());need(rec['tile']==t and rec['kind']==kind and rec['status']=='PASS' and rec['bbox_rd']==list(tb),'raster receipt');need(sha(v['path'])==rec['sha256'] and P.Path(v['path']).stat().st_size==rec['bytes'],'raster identity');inputs[t][kind]={'sha256':rec['sha256'],'receipt_sha256':sha(v['receipt'])}
  for kind in objects:
   p=q[kind];rec=rows[t,kind];need(sha(p)==rec['sha256'],'BGT identity');inputs[t][kind]={'sha256':rec['sha256']};data=json.load(gzip.open(p,'rt'));need(data['bbox_rd']==list(tb) and data['kind']==kind,'BGT bbox');
   for f in data['features']:
    prop=f['properties'];
    if not(prop['eind_registratie'] is None and prop['termination_date'] is None and prop['status']=='bestaand' and prop['plus_status'] in (None,'bestaand')):continue
    g=shape(f['geometry']);
    if not g.intersects(area) or g.intersection(area).area<=0:continue
    k=prop['lokaal_id'];need(g.is_valid,'invalid source geometry');old=objects[kind].get(k)
    if old:need(old[0]==f,'conflicting BGT identity');duplicates[kind]+=1
    else:objects[kind][k]=(f,g)
 return inputs,objects,duplicates

def raster(m,b,kind):
 step=.5 if kind=='DTM' else 1;tr,sz=grid(b,step);out=np.full(sz,np.nan,np.float32) if kind=='DTM' else np.zeros((*sz,3),np.uint8);seen=np.zeros(sz,bool)
 for t in tiles_for(b):
  tb=tilebox(t);q=box(*tb).intersection(box(*b)).bounds;ix=slice_for(b,q,step);p=m['tiles'][t][kind]['path'];
  with rasterio.open(p) as ds:
   need(ds.crs.to_epsg()==28992 and tuple(ds.transform)[:6]==(step,0,tb[0],0,-step,tb[3]) and ds.shape==(round(1000/step),)*2,'raster alignment');v=ds.read(window=from_bounds(*q,transform=ds.transform))
  if kind=='DTM':need(len(v)==2 and np.array_equal(np.isfinite(v[0]),v[1]==1),'DTM mask');v=v[0]
  else:need(len(v)==3 and v.dtype==np.uint8,'RGB type');v=np.moveaxis(v,0,-1)
  need(not seen[ix].any(),'raster overlap');out[ix]=v;seen[ix]=True
 need(seen.all(),'raster missing tile');return out,tr

def mask(gs,b):
 tr,sz=grid(b,.5);return rasterize([(g,1) for g in gs],out_shape=sz,transform=tr).astype(bool) if gs else np.zeros(sz,bool)
def solve(d,wm,bm):
 # Legacy helper is intentionally isolated to this single-worker process.
 need(d.shape[0]==d.shape[1],'square solve');pilot.N=d.shape[0];return pilot.solve(d,wm,bm)[0]
def compare(a,b,wm):
 ok=np.isfinite(a)&np.isfinite(b);v=np.abs(a[ok]-b[ok]);q={'common_cells':int(ok.sum()),'validity_mismatch':int((np.isfinite(a)!=np.isfinite(b)).sum()),'unresolved_land':int((~wm&~np.isfinite(b)).sum()),'p95_m':float(np.quantile(v,.95)) if len(v) else None,'max_m':float(v.max()) if len(v) else None};q['pass']=bool(len(v) and not q['validity_mismatch'] and not q['unresolved_land'] and q['p95_m']<=LIMITS['p95_m'] and q['max_m']<=LIMITS['max_m']);return q

def mesh_export(v,f,h,g,core,group,image,path):
 raw=np.column_stack([v[:,0]-ORIGIN[0],h,ORIGIN[1]-v[:,1]]);q=raw.astype(np.float32).astype(np.float64);err=float(np.max(np.abs(q-raw)));need(err<=LIMITS['max_position_error_m'],'export precision');v3,ix=np.unique(q,axis=0,return_inverse=True);f=ix[f];collapsed=(f[:,0]==f[:,1])|(f[:,1]==f[:,2])|(f[:,0]==f[:,2]);f=f[~collapsed];cross=np.cross(v3[f[:,1]]-v3[f[:,0]],v3[f[:,2]]-v3[f[:,0]])[:,1];zero=cross==0; shore_zero=int(zero.sum()); rd0=np.column_stack([v3[:,0]+ORIGIN[0],ORIGIN[1]-v3[:,2]]);need(not shore_zero or shapely.covers(g.boundary.buffer(LIMITS['geometry_tolerance_m']),shapely.linestrings(rd0[f[zero]])).all(),'distinct collinear interior triangle');f=f[~zero];cross=cross[~zero];f[cross<0]=f[cross<0][:,[0,2,1]]
 rd=np.column_stack([v3[:,0]+ORIGIN[0],ORIGIN[1]-v3[:,2]]);uv=np.column_stack([(rd[:,0]-group[0])/(group[2]-group[0]),(rd[:,1]-group[1])/(group[3]-group[1])]);need((uv>=-1e-6).all() and (uv<=1+1e-6).all(),'UV bounds');uv=np.clip(uv,0,1)
 mat=trimesh.visual.material.PBRMaterial(baseColorTexture=image,metallicFactor=0,roughnessFactor=1);vis=trimesh.visual.TextureVisuals(uv=uv,material=mat);mesh=trimesh.Trimesh(vertices=v3,faces=f,visual=vis,process=False);path.write_bytes(mesh.export(file_type='glb'));dec=trimesh.load(path,force='mesh',process=False);need(np.array_equal(dec.vertices,v3) and np.array_equal(dec.faces,f) and np.all(dec.face_normals[:,1]>0),'GLB readback');uv_err=float(np.max(np.abs(dec.visual.uv-uv)));need(uv_err<=LIMITS['uv_error'],'UV readback');need(np.array_equal(np.asarray(dec.visual.material.baseColorTexture.convert('RGB')),np.asarray(image)),'RGB texture readback')
 tri=shapely.polygons(rd[f]);areas=shapely.area(tri);tol=LIMITS['geometry_tolerance_m'];need((areas>0).all() and shapely.covers(g.buffer(tol),tri).all(),'export triangle coverage');ae=abs(float(areas.sum())-g.area);need(ae<=LIMITS['area_error_m2'],'area error');e=np.sort(np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]),axis=1);e,c=np.unique(e,axis=0,return_counts=True);need(c.max()<=2,'nonmanifold');boundary=e[c==1];need(shapely.covers(g.boundary.buffer(tol),shapely.linestrings(rd[boundary])).all(),'unexpected open edges');edges={}
 for name,axis,val in [('west',0,core[0]-ORIGIN[0]),('east',0,core[2]-ORIGIN[0]),('south',2,ORIGIN[1]-core[1]),('north',2,ORIGIN[1]-core[3])]:
  at=np.float32(val);edge=boundary[np.all(v3[boundary,axis]==at,axis=1)];segments=sorted(tuple(sorted(tuple(map(float,v3[i])) for i in s)) for s in edge);vertices=sorted(tuple(map(float,x)) for x in v3[v3[:,axis]==at]);edges[name]={'vertices':vertices,'segments':segments}
 return {'vertices':len(v3),'faces':len(f),'collapsed_faces':int(collapsed.sum()),'collinear_shore_faces':shore_zero,'position_error_m':err,'area_error_m2':ae,'uv_max_error':uv_err,'texture_readback':'PASS','topology':'PASS'},edges

def main():
 p=argparse.ArgumentParser();p.add_argument('manifest',type=P.Path);p.add_argument('out',type=P.Path);p.add_argument('--bbox',type=int,nargs=4,required=True);a=p.parse_args();b=tuple(a.bbox);need(b[2]-b[0]==b[3]-b[1] and 0<b[2]-b[0]<=LIMITS['max_group_m'] and all(x%4==0 for x in [b[0],b[1],b[2],b[3]]),'square group, 4 m aligned bounds');need(b[2]-b[0]+300<=LIMITS['max_context_m'],'context cap');need(all(sha(sys.modules[k].__file__)==v for k,v in HELPERS.items()),'helper identity');m=json.loads(a.manifest.read_text());outer=expand(b,150);need(box(113000,481000,120000,488000).covers(box(*outer)),'context outside region: explicit boundary policy required');start=time.monotonic();inputs,objs,dups=read_inputs(m,outer);identity=hashlib.sha256(canon({'script':sha(__file__),'helpers':HELPERS,'bbox':b,'inputs':inputs,'limits':LIMITS})).hexdigest()
 if a.out.exists():
  r=json.loads((a.out/'report.json').read_text());need(r['identity']==identity and r['status']=='PASS','existing output conflict');need(all(sha(a.out/k)==v for k,v in r['outputs'].items()),'existing output hash conflict');print('RESUME PASS: existing complete group verified',flush=True);return
 # Temporary path is intentionally retained on failure; final publication uses a single rename.
 a.out.parent.mkdir(parents=True,exist_ok=True);work=P.Path(tempfile.mkdtemp(prefix=a.out.name+'.partial-',dir=a.out.parent));print('Candidate directory:',work,flush=True)
 d,_=raster(m,outer,'DTM');rgb,_=raster(m,b,'RGB');image=Image.fromarray(rgb);image.save(work/'rgb.png');
 w0=[g for f,g in objs['waterdeel'].values() if f['properties']['relatieve_hoogteligging']==0];p0=[g for f,g in objs['pand'].values() if f['properties']['relatieve_hoogteligging']==0];wm=mask(w0,outer);bm=mask(p0,outer);need(not(wm&bm).any(),'same-level raster overlap');wu=shapely.union_all(w0);prev=None;metrics=[];master=None;chosen=None
 for halo in LIMITS['halos_m']:
  c=expand(b,halo);ix=slice_for(outer,c,.5);print('Context',halo,'m',flush=True);g=solve(d[ix],wm[ix],bm[ix]);core=g[slice_for(c,b,.5)];observed=np.isfinite(d[ix])&~wm[ix];need(np.array_equal(g[observed],d[ix][observed]) and np.isnan(g[wm[ix]]).all(),'measured/water invariant')
  if prev is not None:
   q=compare(prev,core,wm[slice_for(outer,b,.5)]);q.update(halo_m=halo);metrics.append(q);print(q,flush=True)
   if q['pass']:master=g;chosen=c;break
  prev=core.copy()
 need(master is not None,'context sensitivity gate not passed');land=box(*chosen).difference(wu);tr,_=grid(chosen,.5);mx=(b[0]+b[2])//2;my=(b[1]+b[3])//2;cores={'SW':(b[0],b[1],mx,my),'SE':(mx,b[1],b[2],my),'NW':(b[0],my,mx,b[3]),'NE':(mx,my,b[2],b[3])};geom={};allv=[]
 for name,c in cores.items():
  g=box(*c).difference(wu);v,f,_=geometry.build(g,c);q=shore.verify(v,f,g);need(q['unexpected_open_edges']==0,'pre-export open edges');geom[name]=(g,v,f);allv.append(v)
 # Compute each unique shared horizontal vertex once, independent of core order.
 vertices,inv=np.unique(np.concatenate(allv),axis=0,return_inverse=True);h,dist=geometry.sample(vertices,master,tr,land);need(np.isfinite(h).all(),'unsupported mesh vertices');stats={};edges={};offset=0
 for name,c in cores.items():
  g,v,f=geom[name];n=len(v);hh=h[inv[offset:offset+n]];offset+=n;print('Export',name,flush=True);stats[name],edges[name]=mesh_export(v,f,hh,g,c,b,image,work/(name+'.glb'))
 pairs=[('SW','east','SE','west'),('NW','east','NE','west'),('SW','north','NW','south'),('SE','north','NE','south')];seams=[]
 for i,ei,j,ej in pairs:
  x,y=edges[i][ei],edges[j][ej];need(x==y,'seam contract conflict '+i+j);seams.append({'a':i,'b':j,'vertices':len(x['vertices']),'segments':len(x['segments']),'xyz_exact':True})
 corner=(float(np.float32(mx-ORIGIN[0])),float(np.float32(ORIGIN[1]-my)));junction=[]
 for k in cores:
  pts={v for edge in edges[k].values() for v in edge['vertices'] if (v[0],v[2])==corner};junction.append(sorted(pts))
 need(all(x==junction[0] for x in junction),'four-way junction conflict')
 # Preserve full object geometry and one canonical owner on global 100 m grid, including objects outside core ownership.
 ownership=[]
 for ident,(f,g) in sorted(objs['pand'].items()):
  if g.intersection(box(*b)).area<=0:continue
  q=g.representative_point();owner=[int(np.floor(q.x/100)*100),int(np.floor(q.y/100)*100)];ownership.append({'id':ident,'owner_rd':owner,'relative_level':f['properties']['relatieve_hoogteligging'],'full_footprint_within_context':bool(box(*chosen).covers(g)),'geometry':f['geometry']})
 write(work/'ownership.json',ownership);write(work/'edge_contracts.json',edges);rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024;need(rss<=LIMITS['max_rss_mib'],'RSS budget');r={'status':'PASS','scope':'one shared solve, four 100m or smaller core meshes; no cross-group reconciliation, roof geometry, water elevation, native or final quality','base_ref':BASE,'identity':identity,'script_sha256':sha(__file__),'helpers':HELPERS,'bbox_rd':b,'inputs':inputs,'limits':LIMITS,'environment':{'python':platform.python_version(),'numpy':np.__version__,'scipy':scipy.__version__,'rasterio':rasterio.__version__,'shapely':shapely.__version__,'trimesh':trimesh.__version__},'chosen_context_bbox':chosen,'halo_comparisons':metrics,'source_values_preserved':'PASS','water_excluded':'PASS','unique_height_vertices':len(vertices),'max_support_m':float(dist.max()),'mesh':stats,'seams':seams,'junction':junction[0],'ownership_count':len(ownership),'source_duplicates':dups,'texture':{'pixel_m':1,'size':image.size,'lossless_readback':'PASS','visual':'NOT_RUN'},'max_rss_mib':rss,'elapsed_s':time.monotonic()-start,'native':'NOT_RUN','outputs':{x.name:sha(x) for x in work.iterdir()}};write(work/'report.json',r);need(not a.out.exists(),'destination conflict');work.rename(a.out);print(json.dumps({k:r[k] for k in ('status','halo_comparisons','mesh','seams','junction','ownership_count','max_rss_mib','elapsed_s')},indent=2),flush=True)
if __name__=='__main__':main()
