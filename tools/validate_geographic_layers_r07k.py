#!/usr/bin/env python3
"""Independent readback and RGB-only texture packaging from R07K mask outputs.
No alpha premultiplication, no claim of runtime UV orientation or land coverage.
"""
import argparse,collections,gzip,hashlib,json,pathlib as P,platform,time
import numpy as np,rasterio,shapely
from rasterio.windows import from_bounds
from shapely.geometry import shape,box
from PIL import Image
R06='4fdc9bade1d02b5aa33fce828301e9957d2316fa4c57802f9c3764f799eab2c4'
R04='60b3f9896ae1373a247381fb7ebbb46306aed04f32f4b00d64ce5d9b0eb29723'
def need(ok,msg):
 if not ok:raise ValueError(msg)
def sha(p):
 with P.Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):return json.load(gzip.open(p,'rt'))
def run(a):
 start=time.monotonic();report=json.load((a.layers/'report.json').open());need(not a.out.exists(),'immutable destination');need(sha(a.r04)==R04 and sha(a.r06)==R06,'source report identity')
 for name,q in report['outputs'].items():p=a.layers/name;need(p.stat().st_size==q['bytes'] and sha(p)==q['sha256'],'asset identity '+name)
 a.out.mkdir();textures=[]
 for kind,fname,step,b in [('central','central_geographic_masks_50cm.tif',.5,report['central_bbox_rd']),('regional','regional_legacy_masks_2m.tif',2,report['region_bbox_rd'])]:
  with rasterio.open(a.layers/fname) as ds:
   data=ds.read();names=ds.descriptions;need(ds.crs.to_epsg()==28992 and list(ds.bounds)==b and ds.res==(step,step) and np.isin(data,[0,1]).all(),'georeference or binary data')
   for i,n in enumerate(names):need(int(data[i].sum())==report['layers'][n][('central' if kind=='central' else 'region')+'_mask_cells'],'layer count')
  packs=[('materials',(0,1,2)),('objects',(3,4,6) if kind=='central' else (3,4,None))]
  if kind=='central':packs.append(('water',(5,None,None)))
  for label,idx in packs:
   arr=np.stack([data[i] if i is not None else np.zeros_like(data[0]) for i in idx],axis=-1)*255;p=a.out/(kind+'_'+label+'_rgb.png');Image.fromarray(arr).save(p);im=Image.open(p);need(im.mode=='RGB' and np.array_equal(np.asarray(im),arr),'RGB readback');textures.append({'file':p.name,'sha256':sha(p),'bytes':p.stat().st_size,'size':[arr.shape[1],arr.shape[0]],'bbox_rd':b,'pixel_m':step,'channels':[names[i] if i is not None else None for i in idx],'north_up':True,'color_space':'linear data, not color','zero_semantics':'no source polygon hit; absence not guaranteed'})
 # Independent per-object area/coverage check and inter-object positive overlap check.
 data=load(a.layers/'central_vector_records.json.gz');wat=load(a.layers/'central_water_triangles.json.gz');central=box(*data['bbox_rd']);f={x['properties']['lokaal_id']:shape(x['geometry']).intersection(central) for x in data['features']['water_level0']};need(len(f)==len(wat['objects'])==report['water_objects'],'water IDs');seen=set();areas=[];max_error=0.;tri_count=0
 for row in wat['objects']:
  ident=row['id'];need(ident not in seen and row['height_m'] is None,'water ID/height');seen.add(ident);g=f[ident];ts=shapely.polygons(np.asarray(row['triangles_rd']));aa=shapely.area(ts);need((aa>0).all() and shapely.is_valid(ts).all(),'water triangle geometry');u=shapely.union_all(ts);delta=g.symmetric_difference(u).area;overlap=abs(float(aa.sum())-u.area);need(delta<=max(1e-5,g.area*1e-9) and overlap<=max(1e-5,g.area*1e-9),'water area partition');max_error=max(max_error,delta,overlap);areas.append(g.area);tri_count+=len(ts)
 need(seen==set(f) and tri_count==report['water_triangles'],'water accounting');union=shapely.union_all(list(f.values()));inter_object_overlap=sum(areas)-union.area
 # Verify actual DTM source for the three outside-owner cells where midpoint probe is not a building or water.
 seam=load(a.layers/'unmatched_seam_diagnosis.json.gz')['segments'];cells=collections.Counter(tuple((np.floor(np.array(r['outward_probe_rd'])/20)*20).astype(int)) for r in seam if r['category']=='other_land');r04=load(a.r04);print('R04 keys',list(r04),flush=True);rows={(r['tile'],r['kind']):r for r in r04['layers']};dtm=[]
 for (x,y),count in sorted(cells.items()):
  t=f'{x//1000*1000}_{y//1000*1000}';p=a.sources/t/'DTM.tif';rec=rows[t,'DTM'];need(sha(p)==rec['sha256'] and p.stat().st_size==rec['bytes'],'DTM identity');b=[x,y,x+20,y+20]
  with rasterio.open(p) as ds:
   w=from_bounds(*b,transform=ds.transform);d,m=ds.read(window=w);need(d.shape==(40,40) and np.array_equal(np.isfinite(d),m==1),'DTM alignment/mask')
  dtm.append({'bbox_rd':list(map(int,b)),'source_tile':t,'source_sha256':rec['sha256'],'segments':count,'cells':int(d.size),'measured':int(np.isfinite(d).sum())})
 result={'schema':1,'base_ref':report['base_ref'],'script_sha256':sha(__file__),'input_report_sha256':sha(a.layers/'report.json'),'environment':{'python':platform.python_version(),'shapely':shapely.__version__,'rasterio':rasterio.__version__,'numpy':np.__version__},'criteria':{'asset_hashes':'PASS','mask_geo_and_binary_readback':'PASS','RGB_texture_readback':'PASS','water_per_object_coverage':'PASS','water_inter_object_overlap':'PASS' if abs(inter_object_overlap)<1e-5 else 'INCONCLUSIVE','water_height':'INCONCLUSIVE','native':'NOT_RUN'},'water_objects':len(f),'water_triangles':tri_count,'maximum_object_partition_error_m2':max_error,'water_inter_object_overlap_m2':inter_object_overlap,'textures':textures,'mapping':'image coordinate u=(RD_east-xmin)/(xmax-xmin), v=(ymax-RD_north)/(ymax-ymin); actual Babylon texture orientation NOT_RUN','outward_probe_nonbuilding_cells':dtm,'seconds':time.monotonic()-start}
 (a.out/'validation.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n');print(json.dumps(result,indent=2),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();[p.add_argument('--'+k,type=P.Path,required=True) for k in ('layers','sources','r04','r06','out')];run(p.parse_args())
