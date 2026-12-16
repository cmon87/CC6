#!/usr/bin/env python3
"""CC6 vegetation candidates; CIR display colors are not calibrated reflectance."""
import argparse, gzip, hashlib, json, pathlib as P, platform, shutil, time
import numpy as np
import rasterio
from rasterio.windows import from_bounds
from rasterio.transform import from_origin
from rasterio.enums import Resampling
from rasterio.features import rasterize
from scipy import ndimage as ndi
from shapely.geometry import shape, box
from PIL import Image
BASE='e6ee05c4f671885eda7167e78d794ac356a49faa'
B=(116200,483800,117400,485000); S=.5; N=2400; TR=from_origin(B[0],B[3],S,S)
CIR={'116000_483000':('1e6YEzgL2p58_TYcxYXpTGGIRUSJHN87m','f1349ac525d035817fb127c32d3c07f8ae06308e450c2a6950764adfc0046925'),'116000_484000':('16yotcTp_tT9Y3a-2iuGxz5-89kqkzS6A','026d269d32ba1f95eb66f4dfda8201dddbc947f7a7a97141b911628c1a0659ce'),'117000_483000':('1PRJsdZqnocvkntAtd_HrswAZVdnW9SiE','0361fedd21c8f4f6c63df5bcc4e759581aca096760443c6195d2e1e1a27919a4'),'117000_484000':('1nBV1uNB7OgXcbMTIUUi9CrP7X7Gl41sM','13bea36a0215cc4a840983cb97ef2f0a7f83d123a63a9effc083dc16b9f0a586')}
R04='60b3f9896ae1373a247381fb7ebbb46306aed04f32f4b00d64ce5d9b0eb29723';R06='4fdc9bade1d02b5aa33fce828301e9957d2316fa4c57802f9c3764f799eab2c4';R07K='05dc7907a9b0ae6c77e5d0c4a81d9a342dc6f522c6f0b071c489e3d594f30b68'
def sha(p):
 with P.Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def need(v,m):
 if not v:raise ValueError(m)
def quant(a):return [float(x) for x in np.quantile(a,[.05,.25,.5,.75,.95])] if len(a) else None
def gt(p,a,names,dtype,nodata=None):
 with rasterio.open(p,'w',driver='GTiff',height=N,width=N,count=len(names),dtype=dtype,crs='EPSG:28992',transform=TR,tiled=True,blockxsize=256,blockysize=256,compress='deflate',nodata=nodata) as d:
  d.write(a)
  for i,s in enumerate(names,1):d.set_band_description(i,s)
 with rasterio.open(p) as d:need(d.crs.to_epsg()==28992 and d.transform==TR and d.descriptions==tuple(names) and np.array_equal(d.read(),a,equal_nan=True),'raster readback')
def run(a):
 t=time.monotonic();need(not a.out.exists(),'immutable destination');need(shutil.disk_usage(a.out.parent).free>=30_100_000_000,'storage reserve')
 for p,h in [(a.r04,R04),(a.r06,R06),(a.layers/'report.json',R07K)]:need(sha(p)==h,'report identity '+str(p))
 rr={(x['tile'],x['kind']):x for p in (a.r04,a.r06) for x in json.load(gzip.open(p,'rt'))['layers']};rk=json.loads((a.layers/'report.json').read_text());inputs={}
 for f in ('central_geographic_masks_50cm.tif','central_vector_records.json.gz'):
  need(sha(a.layers/f)==rk['outputs'][f]['sha256'],'R07K input hash');inputs[f]=sha(a.layers/f)
 with rasterio.open(a.layers/'central_geographic_masks_50cm.tif') as d:
  need(d.crs.to_epsg()==28992 and d.transform==TR and d.shape==(N,N),'mask grid');m=d.read().astype(bool);need(d.descriptions==('road_candidate','vegetated_ground_candidate','unvegetated_ground_candidate','vegetation_object','structure','water_level0','building_level0'),'mask names')
 dtm=np.full((N,N),np.nan,np.float32);dsm=dtm.copy();cir=np.zeros((3,N,N),np.uint8);covered=np.zeros((N,N),np.uint8);ds={}
 for p in a.dsm.glob('*.tiff'):
  with rasterio.open(p) as d:tile=f'{int(d.bounds.left)}_{int(d.bounds.bottom)}'
  if tile in CIR:need(tile not in ds,'duplicate DSM');ds[tile]=p
 need(set(ds)==set(CIR),'DSM four tiles')
 for tile,(drive,h) in CIR.items():
  e,n=map(int,tile.split('_'));bounds=(max(e,B[0]),max(n,B[1]),min(e+1000,B[2]),min(n+1000,B[3]));x0,x1=[round((x-B[0])/S) for x in (bounds[0],bounds[2])];y0,y1=[round((B[3]-y)/S) for y in (bounds[3],bounds[1])];sl=np.s_[y0:y1,x0:x1];hh,ww=y1-y0,x1-x0;inputs[tile]={}
  for kind,path,dst in [('DTM',a.sources/tile/'DTM.tif',dtm),('DSM',ds[tile],dsm)]:
   rec=rr[tile,kind];need(sha(path)==rec['sha256'] and path.stat().st_size==rec['bytes'],'AHN hash '+tile+kind)
   with rasterio.open(path) as d:
    need(d.crs.to_epsg()==28992 and d.transform==from_origin(e,n+1000,.5,.5) and d.shape==(2000,2000) and d.count==2,'AHN grid');z,valid=d.read(window=from_bounds(*bounds,d.transform));need(np.array_equal(np.isfinite(z),valid==1),'AHN support');dst[sl]=z
   inputs[tile][kind]={'sha256':rec['sha256'],'version':rec.get('source_version','AHN5')}
  p=a.cir/f'2026_{tile}_CIR_JPEG_hrl.tif.tiff';need(sha(p)==h,'CIR SHA '+tile)
  with rasterio.open(p) as d:
   need(d.crs.to_epsg()==28992 and d.transform.almost_equals(from_origin(e,n+1000,.05,.05)) and d.shape==(20000,20000) and d.count==3 and not d.overviews(1),'CIR grid/overview')
   for off in range(0,hh,200):
    nrows=min(200,hh-off);top=bounds[3]-off*.5;w=from_bounds(bounds[0],top-nrows*.5,bounds[2],top,d.transform);cir[:,y0+off:y0+off+nrows,x0:x1]=d.read(window=w,out_shape=(3,nrows,ww),resampling=Resampling.average)
  covered[sl]+=1;inputs[tile]['CIR']={'drive_id':drive,'sha256':h,'native_pixel_m':.05,'working_pixel_m':.5,'resampling':'average; no overviews'};print('verified/aligned',tile,flush=True)
 need(np.all(covered==1),'unique grid ownership')
 forbidden=m[5]|m[6]|m[4];nearforbid=ndi.binary_dilation(forbidden,iterations=3);support=np.isfinite(dtm)&~forbidden
 dist,idx=ndi.distance_transform_edt(~support,sampling=.5,return_indices=True);ground=dtm[tuple(idx)];del idx;ground[(dist>3)|forbidden]=np.nan
 paired=np.isfinite(dsm)&np.isfinite(ground)&~nearforbid;ht=dsm-ground;ht[~paired]=np.nan
 red=cir[0].astype(np.float32);green=cir[1].astype(np.float32);score=(red-green)/np.maximum(red+green,1);bright=(red+green)>=40
 clean_green=m[1]&~m[0]&~m[2]&~nearforbid&bright;clean_road=m[0]&~m[1]&~m[2]&~nearforbid&bright;low=paired&(np.abs(ht)<=.5)&support
 pos=score[clean_green&low];neg=score[clean_road&low];need(len(pos)>1000 and len(neg)>1000,'insufficient controls');yy,xx=np.ogrid[:N,:N];training=((yy//100+xx//100)%2)==0
 thr=max(.10,float(np.quantile(score[clean_road&low&training],.95)));hp=score[clean_green&low&~training];hn=score[clean_road&low&~training]
 signal=(score>=thr)&bright&~nearforbid;high=signal&paired&(ht>=2.5)&(ht<=40)&~m[0]
 labels,count=ndi.label(high,structure=np.ones((3,3)));sz=np.bincount(labels.ravel());good=sz>=12;good[0]=False;canopy=good[labels];del labels
 labels,count=ndi.label(canopy,structure=np.ones((3,3)));sizes=np.bincount(labels.ravel());records=[]
 for i,sl in enumerate(ndi.find_objects(labels),1):
  sel=labels[sl]==i;rrr,ccc=np.where(sel);z=ht[sl][sel];k=int(np.argmax(z));r=int(rrr[k]+sl[0].start);c=int(ccc[k]+sl[1].start);e=B[0]+(c+.5)*S;n=B[3]-(r+.5)*S
  records.append({'component_id':i,'rd':[e,n],'peak_relative_height_m':float(z[k]),'height_p95_m':float(np.quantile(z,.95)),'crown_candidate_area_m2':float(sizes[i]*.25),'ground_sample_distance_m':float(dist[r,c]),'ground_sample_m':float(ground[r,c]),'legacy_green_fraction':float(np.mean(m[1][sl][sel])),'status':'CANOPY_COMPONENT_NOT_TREE_COUNT'})
 lowveg=signal&paired&(ht>=-.5)&(ht<2.5)&~m[0];uncertain=signal&~canopy&~lowveg
 sw=np.s_[round((B[3]-484100)/.5):round((B[3]-484040)/.5),round((117180-B[0])/.5):round((117200-B[0])/.5)];gap={'bbox_rd':[117180,484040,117200,484100],'pixels':int(dtm[sw].size),'finite_dtm':int(np.isfinite(dtm[sw]).sum()),'finite_dsm':int(np.isfinite(dsm[sw]).sum()),'building_pixels':int(m[6][sw].sum()),'water_pixels':int(m[5][sw].sum()),'cir_signal_pixels':int(signal[sw].sum()),'road_candidate_pixels':int(m[0][sw].sum()),'max_nearest_measured_ground_m':float(dist[sw].max()),'within_10m':int((dist[sw]<=10).sum()),'status':'INCONCLUSIVE no ground assigned'}
 # Local windows around each water polygon; bank observations are not water levels.
 water=[];features=json.load(gzip.open(a.layers/'central_vector_records.json.gz','rt'))['features']['water_level0']
 for f in features:
  g=shape(f['geometry']).intersection(box(*B));x,y,X,Y=g.bounds;c0=max(0,int(np.floor((x-B[0])/S))-5);c1=min(N,int(np.ceil((X-B[0])/S))+5);r0=max(0,int(np.floor((B[3]-Y)/S))-5);r1=min(N,int(np.ceil((B[3]-y)/S))+5);sl=np.s_[r0:r1,c0:c1];tr=from_origin(B[0]+c0*S,B[3]-r0*S,S,S)
  w=rasterize([(g,1)],out_shape=(r1-r0,c1-c0),transform=tr,dtype='uint8').astype(bool);inner=ndi.binary_erosion(w,iterations=3);edge=ndi.binary_dilation(w,iterations=4)&~w&~forbidden[sl];sample=dtm[sl][edge&np.isfinite(dtm[sl])]
  water.append({'id':f['properties']['lokaal_id'],'interior_pixels':int(inner.sum()),'interior_dsm_finite':int((inner&np.isfinite(dsm[sl])).sum()),'bank_dtm_count':len(sample),'bank_dtm_quantiles_m':quant(sample),'water_level_m':None,'status':'INCONCLUSIVE bank evidence is not peil'})
 a.out.mkdir();gt(a.out/'vegetation_candidates_50cm.tif',np.stack([canopy,lowveg,uncertain,signal,paired,support]).astype(np.uint8),['canopy_candidate','low_vegetation_candidate','uncertain_signal','cir_signal','height_support','measured_ground'],'uint8');gt(a.out/'vegetation_height_candidates_50cm.tif',np.stack([np.where(canopy|lowveg,ht,np.nan),np.where(canopy|lowveg,dist,np.nan)]).astype(np.float32),['relative_surface_height_candidate_m','ground_sample_distance_m'],'float32',np.nan)
 rgb=np.moveaxis(np.stack([canopy,lowveg,uncertain]).astype(np.uint8)*255,0,-1);Image.fromarray(rgb).save(a.out/'vegetation_candidates_rgb.png');need(np.array_equal(np.array(Image.open(a.out/'vegetation_candidates_rgb.png')),rgb),'PNG readback')
 for fn,obj in [('canopy_components.json.gz',{'schema':1,'crs':'EPSG:28992','bbox_rd':B,'records':records}),('water_bank_evidence.json.gz',{'schema':1,'objects':water})]:
  raw=json.dumps(obj,sort_keys=True,allow_nan=False,separators=(',',':')).encode();(a.out/fn).write_bytes(gzip.compress(raw,mtime=0));need(gzip.decompress((a.out/fn).read_bytes())==raw,'JSON readback')
 report={'schema':1,'base_git':BASE,'script_sha256':sha(__file__),'environment':{'python':platform.python_version(),'numpy':np.__version__,'rasterio':rasterio.__version__},'bbox_rd':B,'pixel_m':S,'input_hashes':inputs,'coverage':{'pixels':N*N,'cir_full_grid':int((covered==1).sum()),'finite_dtm':int(np.isfinite(dtm).sum()),'finite_dsm':int(np.isfinite(dsm).sum()),'height_supported_outside_exclusions':int(paired.sum())},'method':{'cir':'display red-green contrast, not physical NDVI','min_brightness':40,'threshold':thr,'road_holdout_fraction_above_threshold':float(np.mean(hn>=thr)),'green_holdout_fraction_above_threshold':float(np.mean(hp>=thr)),'holdout_road_n':len(hn),'holdout_green_n':len(hp),'green_control_quantiles':quant(pos),'road_control_quantiles':quant(neg),'height':'DSM minus measured or nearest measured DTM <=3 m; no source mutation','canopy_height_m':[2.5,40],'minimum_component_pixels':12,'exclusion_buffer_m':1.5,'road_exclusion':'legacy road hit, may omit legitimate overhang','validation':'spatial proxy control, not labelled tree detection accuracy; winter/early spring imagery and time differences may cause omissions'},'vegetation':{'canopy_cells':int(canopy.sum()),'canopy_area_m2':float(canopy.sum()*.25),'components_not_trees':len(records),'low_vegetation_cells':int(lowveg.sum()),'uncertain_signal_cells':int(uncertain.sum()),'canopy_height_quantiles_m':quant(ht[canopy]),'canopy_measured_ground_fraction':float(np.mean(support[canopy])) if canopy.any() else None},'gap':gap,'water':{'objects':len(water),'bank_with_samples':sum(x['bank_dtm_count']>0 for x in water),'interior_dsm_finite':sum(x['interior_dsm_finite'] for x in water),'assigned_levels':0,'status':'INCONCLUSIVE'},'outputs':{p.name:{'sha256':sha(p),'bytes':p.stat().st_size} for p in a.out.iterdir()},'criteria':{'source_hashes':'PASS','grid_alignment':'PASS','candidate_readback':'PASS','true_tree_accuracy':'INCONCLUSIVE','water_levels':'INCONCLUSIVE','terrain_repair':'NOT_RUN','native':'NOT_RUN'},'seconds':time.monotonic()-t}
 (a.out/'report.json').write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+'\n');print(json.dumps(report,indent=2),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();[p.add_argument('--'+x,type=P.Path,required=True) for x in ('sources','dsm','cir','r04','r06','layers','out')];run(p.parse_args())
