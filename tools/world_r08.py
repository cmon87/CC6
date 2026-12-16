#!/usr/bin/python3
"""Offline R08 assembly. Run with input directory (G..L.zip, R.zip, eight AHN files)
and a new output directory. Original meshes are immutable; proxies are not certified."""
import sys, json, zipfile, gzip, platform, ctypes as C, pathlib, hashlib, collections
import numpy as np
import scipy, scipy.spatial as sp, scipy.ndimage as nd
from osgeo import ogr, gdal, osr
from region_transition_r07j import glb,mesh,area2,boundary,sha,need,append,pack
from pathlib import Path
gdal.UseExceptions()
ogr.UseExceptions()
root=Path(__file__).resolve().parents[1]
def config(p):return json.loads((root/p).read_bytes())
cfg=config('config/world_r08.json')
region=config('config/region_r01.json')
sources=config('assets/SOURCES.json')
O=np.array(region['rd_origin'])
gate=cfg['acceptance']
def local(p):return ((np.asarray(p)-O)*[1,-1]).astype('f')
def rd(p):return np.asarray(p)*[1,-1]+O
def geom(f):return ogr.CreateGeometryFromJson(json.dumps(f))
def rect(x,y,w,h):
 return geom(dict(type='Polygon',coordinates=[[[x,y],[x+w,y],[x+w,y+h],[x,y+h],[x,y]]]))
def polys(g):
 if g.IsEmpty():return
 if g.GetGeometryName()=='POLYGON':yield g
 elif g.GetGeometryName() in ('MULTIPOLYGON','GEOMETRYCOLLECTION'):
  for part in g:yield from polys(part)
def raster(g,x,y,w,h,step):
 ds=gdal.GetDriverByName('MEM').Create('',w,h,1,gdal.GDT_Byte)
 ds.SetGeoTransform((x,step,0,y,0,-step))
 mem=ogr.GetDriverByName('Memory').CreateDataSource('')
 crs=osr.SpatialReference();crs.ImportFromEPSG(28992);ds.SetSpatialRef(crs)
 lyr=mem.CreateLayer('area',srs=crs)
 f=ogr.Feature(lyr.GetLayerDefn());f.SetGeometry(g);lyr.CreateFeature(f)
 gdal.RasterizeLayer(ds,[1],lyr,burn_values=[1])
 return ds.ReadAsArray().astype(bool)
# GEOS constrained Delaunay respects polygon holes (unlike OGR point triangulation).
geos=C.CDLL('libgeos_c.so.1')
P=C.c_void_p
def bind(name,ret,*args):
 f=getattr(geos,name);f.restype=ret;f.argtypes=args;return f
ctx=bind('GEOS_init_r',P)()
parse=bind('GEOSGeomFromWKB_buf_r',P,P,C.c_char_p,C.c_size_t)
cdt=bind('GEOSConstrainedDelaunayTriangulation_r',P,P,P)
serialize=bind('GEOSGeomToWKB_buf_r',P,P,P,P)
destroy=bind('GEOSGeom_destroy_r',None,P,P)
free=bind('GEOSFree_r',None,P,P)
def triangulate(g):
 for poly in polys(g):
  if poly.GetArea()<1e-10:continue
  b=bytes(poly.ExportToWkb());a=parse(ctx,b,len(b));need(a,'WKB')
  t=cdt(ctx,a);destroy(ctx,a);need(t,'invalid polygon')
  n=C.c_size_t();b=serialize(ctx,t,C.byref(n));destroy(ctx,t);need(b,'GEOS')
  triangles=ogr.CreateGeometryFromWkb(C.string_at(b,n.value));free(ctx,b)
  for tri in triangles:yield tri.GetGeometryRef(0).GetPoints()[:3]
def read_inputs(base):
 global z,i,R,A,B
 z={}
 for k,h in cfg['archives'].items():
  p=base/(k+'.zip');need(sha(p.read_bytes())==h,k+' SHA');z[k]=zipfile.ZipFile(p)
  need(not z[k].testzip() and len(set(z[k].namelist()))==len(z[k].namelist()),k+' CRC')
 ref=sources['r07l_geographic_world']['evidence']
 b=z['L'].read(ref['world_index_entry']);need(sha(b)==ref['world_index_sha256'],'index');i=json.loads(b)
 need(i['region_bbox_rd']==region['central_bbox'] and i['origin_rd']==list(O) and i['local_restore_only'],'RD')
 for k,v in i['archive_dependencies'].items():need(cfg['archives'][k[-1]]==v['sha256'],'archive')
 def walk(a):
  if type(a)==dict:
   if 'archive' in a and 'entry' in a:raw(a)
   for v in a.values():walk(v)
  if type(a)==list:
   for v in a:walk(v)
 walk(i)
 R={}
 for k,v in sources['source_recovery_r04']['members'].items():
  b=z['R'].read(v['entry']);need(sha(b)==v['sha256'],k);R[k]=json.loads(b)
 A,B=[np.full((2400,2400),np.nan,'f') for _ in range(2)]
 for fn,a in cfg['ahn'].items():
  p=base/fn;need(sha(p.read_bytes())==a['sha256'],'AHN '+fn)
  d=gdal.Open(str(p));x,y=int(fn[:6]),int(fn[7:13]);top=y+1000
  need(d.GetSpatialRef().GetAuthorityCode(None)=='28992' and d.GetGeoTransform()==(x,.5,0,top,0,-.5),'AHN grid')
  h,m=d.ReadAsArray();need(h.shape==(2000,2000) and np.array_equal(np.isfinite(h),m==1),'support')
  dst=A if 'DTM' in fn else B
  X=max(116200,x);Y=min(485000,top);w=2*(min(x+1000,117400)-X);l=2*(Y-max(y,483800))
  r,c=2*(485000-Y),2*(X-116200);u,v=2*(top-Y),2*(X-x)
  dst[r:r+l,c:c+w]=h[u:u+l,v:v+w]
 need(np.isfinite(A).sum()==3910564 and np.isfinite(B).sum()==5444594,'R07L coverage')
def raw(a):
 b=z['L' if a['archive']=='SELF' else a['archive'][-1]].read(a['entry'])
 need(len(b)==a['bytes'] and sha(b)==a['sha256'],a['entry']);return b
def unpack(a):return json.loads(gzip.decompress(raw(a)))
def pixel(p):
 x,y=np.asarray(p).T
 return np.clip(((485000-y)*2).astype(int),0,2399),np.clip(((x-116200)*2).astype(int),0,2399)
def prepare_ground():
 global ground,vectors
 vectors=json.loads(gzip.decompress(z['K'].read('layers/central_vector_records.json.gz')))['features']
 doc=R['pand'];t=doc['metadata']['transform'];feat=doc['feature'];obj=feat['CityObjects'][feat['id']]
 xyz=np.array(feat['vertices'])*t['scale']+t['translate']
 bag=geom(dict(type='MultiPolygon',coordinates=[[xyz[ring,:2].tolist()+[xyz[ring[0],:2].tolist()] for ring in poly] for poly in obj['geometry'][0]['boundaries']]))
 ident=feat['id'].split('.')[-1]
 match,=[f for f in vectors['building_level0'] if f['properties']['bag_pnd']==ident]
 bgt=geom(match['geometry']);support=bgt.Intersection(bag)
 ov=support.GetArea()/bgt.Union(bag).GetArea()
 need(ov>.95 and doc['metadata']['metadata']['referenceSystem'].endswith('/7415'),'3DBAG identity')
 mask=raster(support,116200,485000,2400,2400,.5)
 ring=A[nd.binary_dilation(mask,iterations=10)&~mask&np.isfinite(A)]
 ref=obj['attributes']['b3_h_maaiveld'];valid=len(ring)>100 and abs(np.median(ring)-ref)<gate['city_ground_ring_delta_m']
 # Independently restrict local support by nearby exterior AHN, even if the global gate fails.
 measured=~mask&np.isfinite(A)
 mean=nd.uniform_filter(np.where(measured,A,0.).astype(float),21)
 density=nd.uniform_filter(measured.astype(float),21)
 reliable=measured&(density>.12)
 idx=nd.distance_transform_edt(~reliable,return_distances=False,return_indices=True)
 local_mean=(mean/np.maximum(density,.01))[tuple(idx)]
 fill=mask&~np.isfinite(A)&(np.abs(local_mean-ref)<gate['city_ground_ring_delta_m'])
 report['local_support']='nearest exterior AHN with >=12% samples in 10.5m window and mean within 50cm; provisional under footprint only' 
 work=A.copy();work[fill]=ref
 dist,idx=nd.distance_transform_edt(~np.isfinite(work),return_indices=True)
 # Blend nearby support only in voids. Never change measured DTM, never infer from DSM.
 nearest=work[tuple(idx)];smooth=nd.gaussian_filter(nearest,5)
 ground=np.where(np.isfinite(work),work,nearest+(smooth-nearest)*np.minimum(1,dist/4))
 need(np.array_equal(ground[np.isfinite(A)],A[np.isfinite(A)]),'DTM mutation')
 report['ground']=dict(bag=ident,intersection_over_union=ov,ring_n=len(ring),ring_quantile_m=np.quantile(ring,[.1,.5,.9]).tolist(),
  bag_ground_m=ref,bag_cells=int(fill.sum()),other_inferred_grid_cells=int((dist>0).sum()),max_support_m=float(dist.max()/2),
  gate='PASS' if valid else 'INCONCLUSIVE',method='3DBAG only inside joint footprint and DTM void with local AHN support; remaining preview grid nearest support with gaussian blend, not surveyed')
 print(report['ground'],flush=True)
def water():
 global wet,levels,water_tri,water_y
 banks={a['id']:a for a in unpack(i['water']['bank_evidence'])['objects']}
 items=unpack(i['water']['triangles'])['objects'];ids=[x['id'] for x in items]
 shapes={f['properties']['lokaal_id']:geom(f['geometry']) for f in vectors['water_level0']}
 need(len(ids)==len(set(ids))==gate['water_objects'] and set(ids)==set(shapes)==set(banks),'water ids')
 parent={k:k for k in ids}
 def group(a):
  while a!=parent[a]:a=parent[a]
  return a
 for j,a in enumerate(ids):
  for b in ids[:j]:
   if shapes[a].Intersects(shapes[b]):
    common=shapes[a].Boundary().Intersection(shapes[b].Boundary())
    if common.GetDimension()==1 and common.Length()>.01:parent[group(a)]=group(b)
 levels={};wet=ogr.Geometry(ogr.wkbMultiPolygon)
 for a in ids:
  for g in polys(shapes[a]):wet.AddGeometry(g)
  members=[banks[b] for b in ids if group(b)==group(a)]
  q=[v['bank_dtm_quantiles_m'][0] for v in members];weights=[v['bank_dtm_count']**.5 for v in members]
  avg=np.average(q,weights=weights)
  level=round(float(min(avg,min(q)+.15)-gate['bank_freeboard_m']),3)
  levels[a]=dict(component=group(a),estimated_m=level,bank_p05_m=banks[a]['bank_dtm_quantiles_m'][0],bank_samples=banks[a]['bank_dtm_count'],spread_m=max(q)-min(q))
 wet=wet.UnionCascaded().Intersection(rect(116200,483800,1200,1200))
 water_tri=np.concatenate([np.array(x['triangles_rd']) for x in items])
 water_y=np.repeat([levels[x['id']]['estimated_m'] for x in items],[len(x['triangles_rd']) for x in items])
 report['water']=dict(source='R07L bank_dtm_quantiles_m, R07K BGT',datum='NAP provisional',method='shared boundary >1cm, sqrt(n) weighted mean P05 capped at lowest P05 +15cm, minus 18cm; connectivity is a proxy for peilgebieden',status='INCONCLUSIVE estimated not measured',objects=levels,area_m2=wet.GetArea())
 print('water',len(levels),len(set(group(a) for a in ids)),wet.GetArea(),flush=True)
def xyz(p,y):
 q=local(p);return np.column_stack((q[:,0],y,q[:,1])).astype('f')
def triangles(p,y):
 v=xyz(p.reshape(-1,2),np.broadcast_to(y,p.shape[:-1]).flatten());f=np.arange(len(v)).reshape(-1,3)
 a=area2(v,f);f[a<0]=f[a<0,::-1];f=f[a!=0]
 return v,f
report={}

def image(b):
 gdal.FileFromMemBuffer('/vsimem/src',b)
 try:return gdal.Open('/vsimem/src').ReadAsArray()[:3]
 finally:gdal.Unlink('/vsimem/src')
def picture(j,b):
 q=j['bufferViews'][j['images'][0]['bufferView']];return image(b[q.get('byteOffset',0):][:q['byteLength']])
def projected(v,f):return area2(v,f).sum()/2
def unique(v,f):
 a,idx=np.unique(v,axis=0,return_inverse=True)
 return a,idx.ravel()[f]
def merge(parts):
 vs=[];fs=[];n=0
 for v,f in parts:vs.append(v);fs.append(f.astype('i')+n);n+=len(v)
 return np.concatenate(vs),np.concatenate(fs)
def fill_groups():
 # Only intersect blocks crossing water. Classify remaining 2 m cells directly.
 tiles=i['terrain']['missing_groups'];need(len(set(tiles))==gate['missing_groups'],'ten groups')
 out=[];counts={}
 for tile in tiles:
  x,y=map(int,tile.split('_'));pieces=[]
  for u in range(x,x+200,20):
   for v in range(y,y+200,20):
    block=rect(u,v,20,20)
    waterpart=block.Intersection(wet)
    if waterpart.IsEmpty():
     pieces.extend([[(a,b),(a+2,b),(a+2,b+2)] for a in range(u,u+20,2) for b in range(v,v+20,2)])
     pieces.extend([[(a,b),(a+2,b+2),(a,b+2)] for a in range(u,u+20,2) for b in range(v,v+20,2)])
    elif not block.Within(waterpart):
     for a in range(u,u+20,2):
      for b in range(v,v+20,2):
       cell=rect(a,b,2,2)
       if not cell.Intersects(waterpart):pieces.extend([[(a,b),(a+2,b),(a+2,b+2)],[(a,b),(a+2,b+2),(a,b+2)]])
       else:pieces.extend(triangulate(cell.Difference(waterpart)))
  counts[tile]=len(pieces);out.extend(pieces)
 p=np.array(out);y=ground[pixel(p.reshape(-1,2))].reshape(-1,3)
 report['patch_triangles']=counts
 return unique(*triangles(p,y))
def linekey(p):return tuple(p[[0,2]])
def assemble():
 global central,regional,regional_rgb,detail_rgb
 j,b=glb(raw(i['terrain']['coarse']));need(len(j['meshes'])==49,'49 tiles')
 coarse=[];occupied=set();heights={};regional_rgb=np.empty((3,3500,3500),'B')
 for num,m in enumerate(j['meshes']):
  v,uv,f=mesh(j,b,m);need(np.isfinite(v).all() and (area2(v,f)>0).all(),'coarse')
  tile=tuple(map(int,m['name'].split('_')));x,y=tile
  col=(x-113000)//2;row=(487000-y)//2
  im=j['images'][j['textures'][j['materials'][m['primitives'][0]['material']]['pbrMetallicRoughness']['baseColorTexture']['index']]['source']]
  regional_rgb[:,row:row+500,col:col+500]=picture(dict(images=[im],bufferViews=j['bufferViews']),b)
  q=rd(v[:,[0,2]])
  # Transition fan faces may start inside a 20m cell. Classify by centroid instead.
  cell=(np.floor(q[f].mean(1)/20)*20).astype(int)
  replace=(cell[:,0]>=116180)&(cell[:,0]<=117400)&(cell[:,1]>=483780)&(cell[:,1]<=485000)
  occupied.update(map(tuple,cell[~replace]));coarse.append((v,f[~replace]))
  for a,h in zip(q,v[:,1]):
   key=tuple(np.rint(a).astype(int))
   if max(abs(a-key))<.001 and not(key[0]%20 or key[1]%20):heights[key]=h
 need(len(occupied)*2==sum(len(f) for v,f in coarse),'outer coarse ownership')
 core=[];fixed={};sides=collections.defaultdict(dict)
 detail_rgb=regional_rgb[:,1500:2100,1600:2200].repeat(4,1).repeat(4,2)
 for rec in i['terrain']['cores']:
  j,b=glb(raw(rec));v,uv,f=mesh(j,b,j['meshes'][0]);need(np.isfinite(v).all() and (area2(v,f)>0).all(),'core')
  core.append((v,f))
  x,y=map(int,rec['group'].split('_'));row=2*(484800-y);col=2*(x-116200)
  detail_rgb[:,row:row+400,col:col+400]=picture(j,b).repeat(2,1).repeat(2,2)
  for a in v[np.unique(boundary(f))]:fixed[linekey(a)]=a[1]
 need(len(core)==gate['cores'],'core count')
 v,f=fill_groups()
 for k,a in enumerate(v):v[k,1]=fixed.get(linekey(a),a[1])
 central=merge(core+[(v,f)])
 print('central',projected(*central),wet.GetArea(),flush=True)
 for a in central[0]:
  x,y=rd(a[[0,2]])
  if min(abs(x-116200),abs(x-117400),abs(y-483800),abs(y-485000))>.0001:continue
  for axis,val,other in [(0,x,y),(1,y,x)]:
   if abs(val-round(val))<.0001 and round(val) in ([116200,117400] if axis==0 else [483800,485000]):
    sides[axis,round(val)][a[2-2*axis]]=a
    if abs(other-round(other/20)*20)<.0001:heights[round(x),round(y)]=a[1]
 # Outer background is a provisional support surface, independent of fine DTM.
 gaps=[];ring=[]
 for x in range(113000,120000,20):
  for y in range(481000,488000,20):
   if (x,y) in occupied or (116200<=x<117400 and 483800<=y<485000):continue
   (ring if 116180<=x<=117400 and 483780<=y<=485000 else gaps).append((x,y))
 needs=sorted({(x+u,y+v) for x,y in gaps+ring for u in (0,20) for v in (0,20)}-set(heights))
 if needs:
  d,k=sp.cKDTree(list(heights)).query(needs,k=4);vals=np.array(list(heights.values()))[k]
  heights.update(zip(needs,np.average(vals,weights=1/d,axis=1)))
 def point(p):
  x,z0=local(p);return [x,heights[tuple(p)],z0]
 add=[]
 for x,y in gaps+ring:
  square=[(x,y),(x+20,y),(x+20,y+20),(x,y+20)]
  vs=[]
  for a,b in zip(square,square[1:]+square[:1]):
   vs.append(point(a));axis=int(a[0]!=b[0]);points=sides.get((axis,a[axis]))
   if points:
    p,q=local(a)[1-axis],local(b)[1-axis]
    vs.extend(points[k] for k in sorted(points,reverse=p>q) if min(p,q)<k<max(p,q))
  if len(vs)==4:add.extend([[vs[0],vs[1],vs[2]],[vs[0],vs[2],vs[3]]])
  else:
   center=np.mean([point(p) for p in square],axis=0)
   add.extend([[center,a,b] for a,b in zip(vs,vs[1:]+vs[:1])])
 v=np.asarray(add,'f').reshape(-1,3);f=np.arange(len(v)).reshape(-1,3)
 need((area2(v,f)>0).all(),'regional winding')
 regional=merge(coarse+[unique(v,f)])
 report['terrain']=dict(tiles=49,cores=len(core),inferred_20m_background_cells=len(gaps),transition_cells=len(ring),regional_m2=projected(*regional),central_land_m2=projected(*central),known_internal_delta_m=.00010854005813598633,status='INCONCLUSIVE absolute height, internal seam and background estimates')
 print(report['terrain'],flush=True)

def outer_edges(v,f):
 # Weld by XZ only for geometric diagnosis. Preserve source Y discrepancies.
 q,idx=np.unique(v[:,[0,2]],axis=0,return_inverse=True)
 ids=idx.ravel()[f];e=np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]])
 a=np.sort(idx.ravel()[e],axis=1).astype('int64');k=a[:,0]*len(q)+a[:,1]
 _,first,c=np.unique(k,return_index=True,return_counts=True)
 return v[e[first[c==1]]],int((c>2).sum())
def check_terrain():
 global shore
 t=report['terrain'];total=projected(*central)+projected(*regional)+wet.GetArea()
 need(abs(total-gate['area_m2'])<gate['area_roundoff_m2'],'area')
 t['total_projected_m2']=total
 land=merge([regional,central])
 edges,nonmanifold=outer_edges(*land)
 t['nonmanifold_projected_edges']=nonmanifold
 unmatched=json.loads(z['J'].read('report.json'))['unmatched_edges_local']
 def key(seg):return tuple(sorted(tuple(v) for v in seg))
 all_open={key(e) for e in edges}
 # Independent exact 3D multiplicity of the specific R07J segments.
 target={key(np.array(e,'f')) for e in unmatched};counts=collections.Counter()
 for v,f in (central,regional):
  for e in v[boundary(f)]:
   k=key(e)
   if k in target:counts[k]+=1
 t['prior_unresolved_xyz']=[[list(map(float,p)) for p in k] for k in sorted(target) if counts[k]!=2]
 t['prior_edges_paired_xyz']=sum(counts[k]==2 for k in target)
 residual=[e for e in unmatched if key(np.array(e,'f')) in all_open]
 t['previous_unmatched']=len(unmatched);t['still_unpaired_exact_edges']=len(residual)
 t['residual_exact_length_m']=sum(float(np.linalg.norm(np.diff(np.array(e)[:,[0,2]],axis=0))) for e in residual)
 q=rd(edges[:,:,[0,2]].mean(1));inner=(q[:,0]>113000.01)&(q[:,0]<119999.99)&(q[:,1]>481000.01)&(q[:,1]<487999.99)
 edges=edges[inner];q=q[inner]
 wv,wf=unique(*triangles(water_tri,water_y[:,None]));we,_=outer_edges(wv,wf)
 # Associate land boundary segments to closest shoreline segment, not a water centroid.
 samples=we[:,:,[0,2]];mid=samples.mean(1)
 length=np.linalg.norm(samples[:,1]-samples[:,0],axis=1)
 counts=np.maximum(1,np.ceil(length/.25).astype(int));owner=np.repeat(np.arange(len(counts)),counts)
 fraction=(np.arange(len(owner))-np.repeat(np.cumsum(counts)-counts,counts)+.5)/counts[owner]
 probes=samples[owner,0]+(samples[owner,1]-samples[owner,0])*fraction[:,None]
 tree=sp.cKDTree(probes);idx=owner[tree.query(local(q),k=12)[1]]
 a=samples[idx,0];d=samples[idx,1]-a
 dp=local(q)[:,None]-a
 delta=np.linalg.norm(dp-d*np.clip((dp*d).sum(2)/np.maximum((d*d).sum(2),1e-14),0,1)[:,:,None],axis=2)
 n=np.argmin(delta,axis=1);r=np.arange(len(n));ok=delta[r,n]<.002
 # Exhaustive fallback for ambiguous close parallel segments.
 for k in np.flatnonzero(~ok):
  d=samples[:,1]-samples[:,0];dp=local(q[k])-samples[:,0]
  e=np.linalg.norm(dp-d*np.clip((dp*d).sum(1)/np.maximum((d*d).sum(1),1e-14),0,1)[:,None],axis=1)
  if e.min()<.002:idx[k,n[k]]=e.argmin();ok[k]=True
 top=edges[ok];bot=top.copy();bot[:,:,1]=we[idx[r,n][ok],0,1,None]
 t['prior_low_bank_endpoints']=int((top[:,:,1]<bot[:,:,1]).sum())
 # Conservative preview cap against actual land mesh. Equal preliminary levels
 # share the more conservative cap. Keep the unadjusted estimate and uncertainty.
 original=bot[:,0,1].copy();original_water=wv[:,1].copy()
 for value in np.unique(original):
  chosen=original==value;limit=float(top[chosen,:,1].min())-.015
  if limit>=value:continue
  final=float(np.floor(limit*1000)/1000)
  bot[chosen,:,1]=final;wv[original_water==value,1]=final
  for rec in levels.values():
   if 'pre_cap_m' not in rec and np.float32(rec['estimated_m'])==value:
    rec.update(pre_cap_m=rec['estimated_m'],estimated_m=final)
 t['bank_segments']=len(top);t['bank_vertices_below_estimate']=int((top[:,:,1]<bot[:,:,1]).sum())
 t['other_unpaired_m']=float(np.linalg.norm(np.diff(edges[~ok][:,:,[0,2]],axis=1),axis=2).sum())
 v=np.concatenate([top,bot],axis=1).reshape(-1,3)
 f=(np.arange(len(top))[:,None]*4+[0,1,2,2,1,3]).reshape(-1,3)
 shore=v,f
 print('topology',t,flush=True)
 return wv,wf

def sampler():
 v,f=merge([central,regional]);tri=v[f];tree=sp.cKDTree(tri[:,:,[0,2]].mean(1))
 def sample(q):
  out=np.full(len(q),np.nan)
  for start in range(0,len(q),2048):
   p=q[start:start+2048]
   k=tree.query(p,k=32)[1]
   a,b,c=np.moveaxis(tri[k],2,0)
   b=b-a;c=c-a;x=p[:,0,None]-a[:,:,0];z0=p[:,1,None]-a[:,:,2]
   den=b[:,:,0]*c[:,:,2]-b[:,:,2]*c[:,:,0]
   u=(x*c[:,:,2]-z0*c[:,:,0])/den;w=(z0*b[:,:,0]-x*b[:,:,2])/den
   hit=(u>=-1e-6)&(w>=-1e-6)&(u+w<=1.000001)
   valid=hit.any(1);m=np.arange(len(p));ix=hit.argmax(1)
   out[start:start+len(p)]=np.where(valid,(a[:,:,1]+u*b[:,:,1]+w*c[:,:,1])[m,ix],np.nan)
  return out
 return sample
def placements():
 global lights,props
 sample=sampler()
 box=json.loads(z['R'].read('files/00030/radion_ground_core_1km.json'))['bbox_rd']
 offset=local(np.array(box).reshape(2,2).mean(0)).astype(float)
 reg=unpack(i['lights']['placement'])['records'];primary=np.array([v['local_xz_m'] for v in reg])
 old=np.array(R['lamps']['lamps']);ref=old[old[:,4]==1][:,[0,2]]+offset
 matches=int((sp.cKDTree(ref).query(primary)[0]<.02).sum())
 need(matches>=gate['legacy_light_min_matches_2cm'],'legacy origin cannot be confirmed')
 occ=image(raw(i['materials']['textures'][1]))[2]>0
 def dedup(rows,radius,exclude=False):
  p=np.array([x[1] for x in rows]);h=sample(p)
  blocked=~np.isfinite(h)
  if exclude:
   q=rd(p);inside=((q>=[116200,483800])&(q<[117400,485000])).all(1)
   blocked|=inside&occ[pixel(q)]
  cells=collections.defaultdict(list);result=[]
  for j,(key,(x,z0),attrs) in enumerate(rows):
   if blocked[j]:continue
   a,b=int(x//radius),int(z0//radius)
   if any((u-x)**2+(w-z0)**2<radius**2 for g in range(a-1,a+2) for l in range(b-1,b+2) for u,w in cells.get((g,l),[])):continue
   cells[a,b].append((x,z0));result.append([key,round(float(x),3),round(float(h[j]),3),round(float(z0),3),*attrs])
  return result
 ls=[(v['id'],v['local_xz_m'],[3 if v['source']=='Amsterdam' else 1]) for v in sorted(reg,key=lambda v:v['source'])]
 for name in ['lamps','ring_lamps']:
  for n,(x,_,z0,c,real) in enumerate(R[name]['lamps']):
   if real:ls.append((name+':'+str(n),offset+[x,z0],[c]))
 lights=dedup(ls,1.5)
 tr=R['trees']['trees'];xy=np.array(tr)[:,[0,2]]+offset
 trees=dedup([('trees:'+str(n),xy[n],[r[3],r[4]]) for n,r in enumerate(tr)],.8,True)
 canopy=unpack(i['vegetation']['components'])['records'];anchors=local([r['rd'] for r in canopy])
 d=sp.cKDTree(xy).query(anchors)[0]
 shrubs=dedup([('cluster:'+str(r['component_id']),anchors[n],[round(min(8,np.sqrt(r['crown_candidate_area_m2']/np.pi)),2),round(r['height_p95_m'],2)]) for n,r in enumerate(canopy) if d[n]>max(6,np.sqrt(r['crown_candidate_area_m2']/np.pi)+3)],6,True)
 poles=dedup([('pole:'+str(n),offset+[r[0],r[2]],[]) for n,r in enumerate(R['catenary']['poles'])],.4)
 signals=dedup([('signal:'+str(n),offset+[r[0],r[2]],[]) for n,r in enumerate(R['traffic']['heads'])],.4)
 lines=[]
 for kind,paths in [('span',np.array(R['span_wires']).reshape(-1,2,2)),('wire',[np.array(q)[:,[0,2]] for q in R['catenary']['wires']])]:
  allp=np.concatenate(paths)+offset;y=sample(allp);start=0
  for n,path in enumerate(paths):
   end=start+len(path);h=y[start:end];p=allp[start:end];start=end
   if len(p)>1 and np.isfinite(h).all():lines.append([kind+':'+str(n),np.round(np.column_stack([p[:,0],h+(6 if kind=='wire' else 7),p[:,1]]),3).tolist()])
 props=dict(trees=trees,clusters=shrubs,lights=lights,poles=poles,signals=signals,lines=lines)
 report['placements']=dict(counts={k:len(v) for k,v in props.items()},legacy_xz_offset_m=offset.tolist(),light_matches_2cm=matches,tree_records_central=int((np.abs(xy)<500).all(1).sum()),method='triangle interpolation; drop unsupported; Amsterdam/BGT before real legacy only within 1.5m; tree proxy spacing 0.8m; no legacy Y; unmatched canopy clusters only; traffic heads, no moving vehicles',status='INCONCLUSIVE identity, legacy nonlight transform and model heights')
 print(report['placements'],flush=True)
def buildings():
 roof=[];walls=[];windows=[];meta=[];rng=np.random.default_rng(864)
 candidates={p:a['id'] for a in cfg['catalog']['sources'] for p in a['pand_candidates']}
 ids={a['id'] for a in unpack(i['buildings']['placement'])['features']}
 for item in vectors['building_level0']:
  f=item['properties'];bag=f.get('bag_pnd');key=f['lokaal_id'];g=geom(item['geometry'])
  g=g.Intersection(rect(116200,483800,1200,1200))
  if not g.IsValid():g=g.MakeValid()
  if g.GetArea()<.1:continue
  # The same footprint defines the DSM sample, roof, wall rings and courtyards.
  x0,x1,y0,y1=g.GetEnvelope();r,c=pixel([[x0,y1],[x1,y0]])
  sl=np.s_[r[0]:r[1]+1,c[0]:c[1]+1]
  h,w=B[sl].shape
  a=raster(g,116200+c[0]/2,485000-r[0]/2,w,h,.5)
  heights=B[sl][a&np.isfinite(B[sl])]
  if not a.any():continue
  base=float(np.median(ground[sl][a]));method='DSM70'
  if bag==report['ground']['bag']:
   top=sources['source_recovery_r04']['members']['pand']['roof_70p_nap_m'];method='3DBAG_lod11_fallback'
  elif len(heights)>=6:top=float(np.quantile(heights,.7))
  else:top=base+3;method='proxy'
  if top<base+2 or top>base+150:top=base+3;method='proxy'
  faces=list(triangulate(g))
  if not faces:continue
  start=len(roof);roof.extend([[(*p[:2],top) for p in ring] for ring in faces])
  meta.append([key,bag,candidates.get(bag),key in ids,round(base,3),round(top,3),method,start,len(faces)])
  for part in polys(g):
   for ring in part:
    q=np.array(ring.GetPoints())[:,:2];floor=np.minimum(ground[pixel(q)]-.5,base-1)
    for n,(p,b) in enumerate(zip(q,q[1:])):
     bottom=min(floor[n],floor[n+1]);v=(*p,bottom);u=(*b,bottom);t=(*p,top);d=(*b,top)
     walls.extend([[v,u,t],[u,d,t]])
     length=np.linalg.norm(p-b)
     if length<3.2 or top-base<4:continue
     tangent=(b-p)/length;normal=tangent[::-1]*[1,-1]*.06
     # Surface orientation differs between exterior and courtyard rings.
     probe=ogr.Geometry(ogr.wkbPoint);probe.AddPoint_2D(*((b+p)/2+normal))
     if g.Contains(probe):normal=-normal
     for y in np.arange(base+1.6,top-1,3.05):
      for l in np.arange(1.6,length-.65,3.45):
       if rng.random()>.24:continue
       m=p+tangent*l+normal;u=m-tangent*.72;v=m+tangent*.72
       windows.extend([[(*u,y),(*v,y),(*u,y+1.23)],[(*v,y),(*v,y+1.23),(*u,y+1.23)]])
 props['buildings']=meta
 report['buildings']=dict(count=len(meta),methods=dict(collections.Counter(a[6] for a in meta)),catalog_candidates=sum(a[2]!=None for a in meta),catalog_auto_placed=0,windows=len(windows)//2,scope='BGT level0 clipped, roof proxies without model acceptance, deterministic window proxies, skip subpixel')
 def convert(rows):
  a=np.asarray(rows).reshape(-1,3);v=xyz(a[:,:2],a[:,2]);return unique(v,np.arange(len(a)).reshape(-1,3))
 print(report['buildings'],flush=True)
 return dict(roofs=convert(roof),walls=convert(walls),windows=convert(windows))

def night(rgb,central_zone):
 # Bake in map space. Shared RD alignment for both atlases, independent of camera or eye.
 scale=.5 if central_zone else 2
 x,_,_,top=i['central_bbox_rd'] if central_zone else region['central_bbox']
 size=rgb.shape[1];masks=i['materials']['textures'];data=image(raw(masks[0 if central_zone else 3]))
 veg=image(raw(i['vegetation']['texture'])) if central_zone else image(raw(masks[4]))
 lamps=np.zeros((size,size),'f')
 for _,u,_,v,kind in lights:
  c=int((O[0]+u-x)//scale);r=int((top-O[1]+v)//scale)
  if 0<=r<size and 0<=c<size:lamps[r,c]+= [1,.75,.48,.8][kind]
 pool=nd.gaussian_filter(lamps,4/scale)*(80/scale**2)+nd.gaussian_filter(lamps,11/scale)*(38/scale**2)
 out=np.empty_like(rgb)
 for start in range(0,size,200):
  sl=np.s_[start:start+200,:];grey=rgb[:,sl[0]].mean(0,dtype='f')/255
  row,col=np.ogrid[start:start+len(grey),:size];east=x+scale*col;north=top-scale*row
  road=data[0][sl]>0;green=(data[1][sl]>0)|(veg[0][sl]>0)
  snow=np.clip((grey-.18)*1.6+.17*np.sin(east*.049)*np.cos(north*.037)+.15*green,0,1)*np.where(road,.22,1.)
  for k in range(3):
   base=[8,13,22][k]+grey*[29,34,41][k]+snow*[52,60,67][k]
   out[k][sl]=np.clip(base+pool[sl]*[115,76,34][k],0,255)
 ds=gdal.GetDriverByName('MEM').Create('',size,size,3,gdal.GDT_Byte)
 for n in range(3):ds.GetRasterBand(n+1).WriteArray(out[n])
 path='/vsimem/bake.jpg';d=gdal.GetDriverByName('JPEG').CreateCopy(path,ds,options=['QUALITY=94']);d=None
 b=bytes(gdal.VSIGetMemFileBuffer_unsafe(path));gdal.Unlink(path);return b
def build_glb(parts):
 j=dict(asset={'version':'2.0','generator':'CC6 R08 preview'},scene=0,scenes=[{'nodes':[]}],nodes=[],meshes=[],materials=[],textures=[],images=[],samplers=[dict(wrapS=33071,wrapT=33071)],bufferViews=[],accessors=[],buffers=[{}],extensionsUsed=['KHR_materials_unlit'])
 b=bytearray();counts={}
 colors=dict(water=[.009,.029,.047],banks=[.033,.043,.058],roofs=[.15,.187,.24],walls=[.046,.055,.073],windows=[1.,.51,.19])
 for name,(v,f) in parts.items():
  v=v.astype('<f4');f=f.astype('<u4')
  need(np.isfinite(v).all() and len(f) and f.max()<len(v),name)
  if name in ('central','region','water'):need((area2(v,f)>0).all(),name+' winding')
  # Remove only zero area degenerates from derived vertical walls.
  if name in ('walls','banks','windows','roofs'):
   a=v[f];f=f[(np.cross(a[:,1]-a[:,0],a[:,2]-a[:,0])!=0).any(1)]
  mat=dict(name=name,doubleSided=True,extensions={'KHR_materials_unlit':{}},pbrMetallicRoughness={'baseColorFactor':colors.get(name,[1.,1.,1.])+[1.],'metallicFactor':0,'roughnessFactor':1})
  attr={'POSITION':append(j,b,v,34962)}
  if name in ('central','region'):
   iscore=name=='central';x,_,right,top=i['central_bbox_rd'] if iscore else region['central_bbox']
   uv=((rd(v[:,[0,2]])-[x,top])*[1,-1]/(right-x)).astype('<f4')
   need(uv.min()>-.001 and uv.max()<1.001,'UV')
   attr['TEXCOORD_0']=append(j,b,uv,34962)
   imagebytes=night(detail_rgb if iscore else regional_rgb,iscore)
   while len(b)%4:b.append(0)
   idx=len(j['images']);mat['pbrMetallicRoughness']['baseColorTexture']={'index':idx}
   j['textures'].append(dict(source=idx,sampler=0));j['images'].append(dict(bufferView=len(j['bufferViews']),mimeType='image/jpeg'))
   j['bufferViews'].append(dict(buffer=0,byteOffset=len(b),byteLength=len(imagebytes)));b.extend(imagebytes)
  n=len(j['nodes']);j['nodes'].append(dict(name=name,mesh=n));j['scenes'][0]['nodes'].append(n);j['materials'].append(mat)
  j['meshes'].append(dict(name=name,primitives=[dict(attributes=attr,material=n,indices=append(j,b,f.reshape(-1,1),34963))]))
  counts[name]=len(f)
 report['triangles']=counts
 return pack(j,b)
def encode(a):return json.dumps(a,allow_nan=False,sort_keys=True,separators=(',',':')).encode()
def run(base,out):
 print('R08: verify archives and GDAL grids',flush=True)
 read_inputs(base);prepare_ground();water();assemble()
 waterpart=check_terrain();placements()
 parts=dict(region=regional,central=central,water=waterpart,banks=shore,**buildings())
 binary=build_glb(parts)
 report.update(schema='cc6.world.r08/1',parent_git=cfg['parent_git'],config_sha=sha(encode(cfg)),script_sha=sha(Path(__file__).read_bytes()),archives=cfg['archives'],environment=dict(python=platform.python_version(),numpy=np.__version__,scipy=scipy.__version__,gdal=gdal.VersionInfo('--version'),geos=[ogr.GetGEOSVersionMajor(),ogr.GetGEOSVersionMinor(),ogr.GetGEOSVersionMicro()]),native='NOT_RUN',status='INCONCLUSIVE',rollback='R07E',origin_rd=list(O),bbox_rd=region['central_bbox'])
 content={'world.glb':binary,'instances.json':encode(props)}
 report['files']={k:dict(bytes=len(v),sha256=sha(v)) for k,v in content.items()}
 content['report.json']=encode(report)
 out.mkdir(parents=True,exist_ok=False)
 with zipfile.ZipFile(out/'world.zip','x') as archive:
  for k,b in content.items():
   archive.writestr(zipfile.ZipInfo(k),b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=5)
 print('R08 assembled',out,sha((out/'world.zip').read_bytes()),flush=True)
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]))

