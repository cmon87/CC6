#!/usr/bin/env python3
"""Independent geographic mask channels. Legacy geometry-only layers are candidates.
No inferred heights, classification precedence or claim of current complete coverage.
"""
import argparse, collections, gzip, hashlib, json, pathlib as P, platform, shutil, time
import numpy as np
import rasterio, shapely
from rasterio.features import rasterize
from rasterio.transform import from_origin
from shapely.geometry import shape, box, mapping
from PIL import Image
BASE='3b13b11c84e00c5bd3fa0f5be1aadf3e4be20933'
REGION=(113000,481000,120000,488000); CENTRAL=(116200,483800,117400,485000); ORIGIN=(116736.927,484336.787)
LEGACY={
 'wegdeel.json':('road_candidate','79d7faea0de7da821e055ce6e24cf0b0eea23624b957060a09907eb26e31b8b5'),
 'begroeidterreindeel.json':('vegetated_ground_candidate','35ee889925f922cd75f77c319b3b6dbb6d25f313ad1488ca6578efb13cb33098'),
 'onbegroeidterreindeel.json':('unvegetated_ground_candidate','34af561ce3c49cec888197b6f9fe3a8b19cb43987feed902c5a72b13bfa4e63e'),
 'vegetatieobject_vlak.json':('vegetation_object','3c1710cb8406d59a68167b1a9bfc6d04f8a2c81ac2fa5c75a34775aea16fa6c1'),
 'kunstwerkdeel_vlak.json':('structure','b013b0d4a687a31ecedfca3f1a2f73cc91d68871111fe104eafa56b55f6d0abd')}
R06='4fdc9bade1d02b5aa33fce828301e9957d2316fa4c57802f9c3764f799eab2c4';R07J='f71082ab0cc831a6a2f6d410fb638dbb1ef1208fa24c7850f5cbdc05e2357013'
LAYERS=[v[0] for v in LEGACY.values()]+['water_level0','building_level0']
def need(ok,msg):
 if not ok: raise ValueError(msg)
def sha(p):
 with P.Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def active(p):return p['eind_registratie'] is None and p['termination_date'] is None and p['status']=='bestaand' and p['plus_status'] in (None,'bestaand')
def parts(g):
 if g.geom_type=='Polygon':return [g] if g.area>0 else []
 if g.geom_type in ('MultiPolygon','GeometryCollection'):return [p for q in g.geoms for p in parts(q)]
 return []
def grid(b,step):return from_origin(b[0],b[3],step,step),(round((b[3]-b[1])/step),round((b[2]-b[0])/step))
def raster(gs,b,step):
 tr,sz=grid(b,step);return rasterize(((g,1) for g in gs),out_shape=sz,transform=tr,dtype='uint8') if gs else np.zeros(sz,np.uint8)
def out_raster(p,arr,b,step,names):
 tr,sz=grid(b,step);need(arr.shape==(len(names),*sz),'shape')
 with rasterio.open(p,'w',driver='GTiff',width=sz[1],height=sz[0],count=len(names),dtype='uint8',crs='EPSG:28992',transform=tr,compress='deflate',tiled=True,blockxsize=256,blockysize=256) as d:
  d.write(arr)
  for i,n in enumerate(names,1):d.set_band_description(i,n)
 with rasterio.open(p) as d:need(d.crs.to_epsg()==28992 and d.transform==tr and d.descriptions==tuple(names) and np.array_equal(d.read(),arr),'TIFF readback')
def dumpgz(p,x):
 p.write_bytes(gzip.compress(canon(x),mtime=0));need(json.loads(gzip.decompress(p.read_bytes()))==json.loads(canon(x)),'JSON readback')
def legacy(path,region,central):
 kind,h=LEGACY[path.name];need(sha(path)==h,str(path)+' hash');raw=json.loads(path.read_bytes());fs=raw['features'] if isinstance(raw,dict) else raw
 propkeys=collections.Counter(); counts=collections.Counter(); bounds=[];seen={};gg=[];cg=[];records=[]
 for f in fs:
  p=f.get('properties') or {};counts['raw']+=1;propkeys.update(p.keys());semantic=all(k in p for k in ('lokaal_id','version','eind_registratie','termination_date','status','plus_status','relatieve_hoogteligging'))
  if semantic and not active(p):counts['inactive']+=1;continue
  if semantic and p['relatieve_hoogteligging']!=0:counts['nonzero_level']+=1;continue
  try:g=shape(f['geometry'])
  except (ValueError,TypeError,KeyError):counts['invalid_parse']+=1;continue
  if g.is_empty:counts['empty']+=1;continue
  if not np.isfinite(g.bounds).all():counts['nonfinite']+=1;continue
  bounds.append(g.bounds)
  if not g.is_valid:counts['invalid_geometry']+=1;continue
  if not g.intersects(region):counts['outside']+=1;continue
  if g.geom_type not in ('Polygon','MultiPolygon'):counts['nonpolygon']+=1;continue
  fingerprint=hashlib.sha256(shapely.to_wkb(shapely.normalize(g))).hexdigest();key=(p['lokaal_id'],p['version']) if semantic else fingerprint
  if key in seen:
   need(seen[key]==fingerprint,'conflicting duplicate source geometry');counts['duplicates']+=1;continue
  seen[key]=fingerprint;clipped=parts(g.intersection(region))
  if not clipped:counts['zero_area']+=1;continue
  gg.extend(clipped);counts['in_region']+=1
  if g.intersects(central):
   cc=parts(g.intersection(central));cg.extend(cc)
   if cc:
    counts['in_central']+=1
    if semantic:records.append({'type':'Feature','properties':p,'geometry':mapping(g)})
 b=np.array(bounds);extent=[*b[:,:2].min(0),*b[:,2:].max(0)] if len(b) else None
 return gg,cg,records,{'counts':dict(counts),'source_bbox_rd':extent,'property_keys':dict(propkeys),'source_sha256':h,'identity':'source ID/version where present; otherwise normalized geometry fingerprint','coverage':'INCONCLUSIVE','classification':'CANDIDATE_ONLY'}
def run(a):
 start=time.monotonic();need(not a.out.exists(),'immutable destination');need(shutil.disk_usage(a.out.parent).free>=30_100_000_000,'storage reserve');need(sha(a.r06)==R06 and sha(a.transition)==R07J,'accepted report identity');r06=json.load(gzip.open(a.r06,'rt'));rows={(r['tile'],r['kind']):r for r in r06['layers']};region=box(*REGION);central=box(*CENTRAL);reg=[];fine=[];reports={};features={};allobj={'waterdeel':{},'pand':{}};source_hashes={}
 checkpoint=a.out.parent/'checkpoints';checkpoint.mkdir(exist_ok=True)
 for fname,(kind,h) in LEGACY.items():
  print('Process',fname,flush=True);need(sha(a.legacy/fname)==h,'legacy input hash')
  cache=checkpoint/(kind+'.npz');receipt=checkpoint/(kind+'.json')
  if cache.exists() and receipt.exists():
   q=json.loads(receipt.read_text());need(q['script_sha256']==sha(__file__) and q['cache_sha256']==sha(cache) and q['source_sha256']==h,'checkpoint identity');z=np.load(cache,allow_pickle=False);reg.append(z['regional']);fine.append(z['central']);r=q['report'];cr=q['records'];print('REUSE',kind,flush=True)
  else:
   need(not cache.exists() and not receipt.exists(),'incomplete checkpoint; preserve and inspect');gg,cg,cr,r=legacy(a.legacy/fname,region,central);reg.append(raster(gg,REGION,2));fine.append(raster(cg,CENTRAL,.5));r.update(region_mask_cells=int(reg[-1].sum()),central_mask_cells=int(fine[-1].sum()));np.savez_compressed(cache,regional=reg[-1],central=fine[-1]);receipt.write_bytes(canon({'script_sha256':sha(__file__),'cache_sha256':sha(cache),'source_sha256':h,'report':r,'records':cr}));del gg,cg
  reports[kind]=r
  if cr:features[kind]=cr
  print(kind,r['counts'],r['source_bbox_rd'],flush=True)
 for t in sorted(a.sources.iterdir()):
  if not t.is_dir() or (t.name,'waterdeel') not in rows:continue
  source_hashes[t.name]={}
  for kind in allobj:
   p=t/(kind+'.json.gz');rec=rows[t.name,kind];need(sha(p)==rec['sha256'] and p.stat().st_size==rec['bytes'],'R06 source hash');source_hashes[t.name][kind]=rec['sha256'];d=json.load(gzip.open(p,'rt'));need(d['bbox_rd']==rec['bbox_rd'] and d['kind']==kind,'source bbox/kind')
   for f in d['features']:
    q=f['properties']
    if not active(q):continue
    key=q['lokaal_id'];old=allobj[kind].get(key);need(old is None or old==f,'conflicting BGT identity');allobj[kind][key]=f
 need(len(source_hashes)==6,'six source tiles required')
 water_polys=[];building_polys=[]
 for kind,layer in [('waterdeel','water_level0'),('pand','building_level0')]:
  gs=[];ff=[];counts=collections.Counter()
  for key,f in sorted(allobj[kind].items()):
   g=shape(f['geometry']);need(g.is_valid and g.geom_type in ('Polygon','MultiPolygon'),'invalid accepted BGT geometry');q=f['properties']
   if q['relatieve_hoogteligging']!=0:counts['nonzero_level']+=1;continue
   if g.intersects(central) and g.intersection(central).area>0:
    counts['central']+=1;gs.extend(parts(g.intersection(central)));ff.append(f)
   (water_polys if kind=='waterdeel' else building_polys).append(g)
  fine.append(raster(gs,CENTRAL,.5));features[layer]=ff;reports[layer]={'counts':dict(counts),'unique_source_ids':len(allobj[kind]),'central_mask_cells':int(fine[-1].sum()),'coverage':'six verified source tiles only','classification':'current accepted BGT same-level footprint, not elevation'}
 reg=np.stack(reg);fine=np.stack(fine);central_over=(fine[:3].sum(0)>1);unknown=(fine.sum(0)==0);water_build=(fine[5]&fine[6]).astype(bool)
 water_tri=[];water_area=0.;tri_area=0.
 for f in features['water_level0']:
  g=shape(f['geometry']).intersection(central);pp=parts(g);a0=sum(p.area for p in pp);ts=[t for p in pp for t in shapely.constrained_delaunay_triangles(p).geoms];area=sum(t.area for t in ts);need(abs(area-a0)<=max(1e-6,a0*1e-9),'water area');buf=g.buffer(1e-8);shapely.prepare(buf);need(all(buf.covers(t) for t in ts),'water triangulation coverage');water_area+=a0;tri_area+=area;water_tri.append({'id':f['properties']['lokaal_id'],'height_m':None,'triangles_rd':[[list(x) for x in t.exterior.coords[:3]] for t in ts]})
 trans=json.load(a.transition.open());water_union=shapely.union_all(water_polys);building_union=shapely.union_all(building_polys);shapely.prepare(water_union);shapely.prepare(building_union)
 idx=json.load(a.detail_index.open());groups={tuple(map(int,c['group'].split('_'))) for c in idx['cores']};need(len(groups)==26 and len(idx['cores'])==104,'detail scope')
 def owner(p):return tuple((np.floor(np.array(p)/200)*200).astype(int))
 seam=[];summary=collections.defaultdict(lambda:[0,0.])
 for s in trans['unmatched_edges_local']:
  xy=np.array([(p[0]+ORIGIN[0],ORIGIN[1]-p[2]) for p in s]);mid=xy.mean(0);v=xy[1]-xy[0];length=float(np.linalg.norm(v));need(length>0,'edge length');n=np.array([-v[1],v[0]])/length;one=mid+n;two=mid-n;inside=[owner(p) in groups for p in (one,two)]
  if sum(inside)!=1:category='ambiguous_owner';probe=None
  else:
   probe=(two if inside[0] else one);point=shapely.Point(*probe);category='water_footprint' if water_union.covers(point) else 'building_footprint' if building_union.covers(point) else 'other_land'
  seam.append({'edge_local':s,'length_m':length,'outward_probe_rd':probe.tolist() if probe is not None else None,'category':category});summary[category][0]+=1;summary[category][1]+=length
 need(len(seam)==trans['unmatched_transition_edges'] and abs(sum(r['length_m'] for r in seam)-trans['unmatched_transition_length_m'])<1e-6,'seam accounting')
 a.out.mkdir();out_raster(a.out/'regional_legacy_masks_2m.tif',reg,REGION,2,LAYERS[:5]);out_raster(a.out/'central_geographic_masks_50cm.tif',fine,CENTRAL,.5,LAYERS)
 for name,arr in [('central_materials_rgba.png',fine[[0,1,2,5]]),('central_objects_rgb.png',fine[[3,4,6]])]:
  pix=np.moveaxis(arr,0,-1)*255;Image.fromarray(pix).save(a.out/name);need(np.array_equal(np.asarray(Image.open(a.out/name)),pix),'PNG readback')
 for name,obj in [('central_vector_records.json.gz',{'schema':1,'crs':'EPSG:28992','bbox_rd':CENTRAL,'features':features}),('central_water_triangles.json.gz',{'schema':1,'crs':'EPSG:28992','bbox_rd':CENTRAL,'height_status':'INCONCLUSIVE','objects':water_tri}),('unmatched_seam_diagnosis.json.gz',{'schema':1,'method':'one metre outward midpoint probe only','segments':seam})]:dumpgz(a.out/name,obj)
 report={'schema':1,'base_ref':BASE,'script_sha256':sha(__file__),'environment':{'python':platform.python_version(),'numpy':np.__version__,'shapely':shapely.__version__,'rasterio':rasterio.__version__},'scope':'independent source masks and horizontal water topology, not final materials, geographic coverage or native rendering','status':'INCONCLUSIVE','source_hashes':source_hashes,'legacy_sources':LEGACY,'layers':reports,'region_bbox_rd':REGION,'central_bbox_rd':CENTRAL,'central_overlap_cells_legacy_road_green_bare':int(central_over.sum()),'central_unclassified_cells':int(unknown.sum()),'central_water_building_overlap_cells':int(water_build.sum()),'water_objects':len(water_tri),'water_triangles':sum(len(t['triangles_rd']) for t in water_tri),'water_footprint_area_m2':water_area,'water_triangulated_area_m2':tri_area,'water_height':'INCONCLUSIVE','seam_probe':dict(summary),'outputs':{p.name:{'bytes':p.stat().st_size,'sha256':sha(p)} for p in a.out.iterdir()},'criteria':{'source_identity':'PASS','mask_readback':'PASS','water_horizontal_area':'PASS','seam_accounting':'PASS','legacy_coverage':'INCONCLUSIVE','geometry_currentness':'INCONCLUSIVE','materials_native':'NOT_RUN','water_elevation':'INCONCLUSIVE','terrain_repair':'NOT_RUN'},'seconds':time.monotonic()-start}
 (a.out/'report.json').write_bytes(canon(report)+b'\n');print(json.dumps(report,indent=2),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();[p.add_argument('--'+k,required=True,type=P.Path) for k in ('legacy','sources','r06','transition','detail-index','out')];run(p.parse_args())
