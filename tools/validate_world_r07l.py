#!/usr/bin/env python3
"""Validate R07L output and build a hash-pinned, deduplicated world dependency contract.
This is not a Babylon runtime or a release promotion.
"""
import argparse, gzip, hashlib, json, pathlib as P, zipfile, time, platform
import numpy as np
import rasterio
from scipy import ndimage as ndi
from PIL import Image
from vegetation_r07l import B,N,TR,sha,need,BASE
ARCHIVES={
 'R07G':('1VwUNUXd05eSbJQWqInrEVgw_CrmzTmj-','CC6_R07G_CENTRAL_GROUPS_44e1044.zip','0b46c9f849390b075e3a2851252b7704862ab0c8cc822ba2564f11b3cc526e25'),
 'R07H':('1vmcO3Yh5yhs2rdInlddu0TpPk0waX1Cb','CC6_R07H_CENTRAL_COMPLETE_PROOF_0ce680d.zip','817096c599356638d485d796edf7bf40adf6cf40d1894b72f2190d7d39a0dbc1'),
 'R07I':('1i7pUQXzbVZY-RFjTtdl0ypy4aOc69KD0','CC6_R07I_CENTRAL_ASSEMBLY_VERIFIED_cc1a78d.zip','bc1d2a8b0b61f4d36a348ad96524b4e1fbf6e817d42f9bef28f1174587c280df'),
 'R07J':('1mmmMqQ2IrnBxmHgK_lO3FOQvia_cW1B4','CC6_R07J_REGIONAL_INTEGRATION_4c453b1.zip','5ad09abae1e79bee8ee296f7962d44f3a1ace40da87c99df77743d332871fe46'),
 'R07K':('1iQW_ZEyGF2TCfIzALT0VcL2bFPoQBuwg','CC6_R07K_GEOGRAPHIC_LAYERS_3b13b11.zip','9d4b851b394d24b696f801f46e6a1022a8dee46b86a0ec268ebca1a7f349f13a')}
def h(b):return hashlib.sha256(b).hexdigest()
def dump(p,v):p.write_text(json.dumps(v,indent=2,sort_keys=True,allow_nan=False)+'\n')
def run(a):
 t=time.monotonic();need(not a.out.exists(),'immutable destination');r=json.loads((a.candidate/'report.json').read_text());need(r['base_git']==BASE,'base identity')
 for name,rec in r['outputs'].items():need(sha(a.candidate/name)==rec['sha256'] and (a.candidate/name).stat().st_size==rec['bytes'],'candidate hash '+name)
 zz={};refs={};ids={}
 for k,(id,name,digest) in ARCHIVES.items():
  p=a.archives/name;need(sha(p)==digest,'archive hash '+k);zz[k]=zipfile.ZipFile(p);refs[k]={'drive_id':id,'filename':name,'sha256':digest,'bytes':p.stat().st_size};ids[id]=k
 def entry(k,n,expected=None):
  raw=zz[k].read(n);digest=h(raw);need(expected is None or digest==expected,'archive entry '+k+'/'+n);return {'archive':k,'entry':n,'sha256':digest,'bytes':len(raw)}
 with rasterio.open(a.candidate/'vegetation_candidates_50cm.tif') as d:
  need(d.crs.to_epsg()==28992 and d.transform==TR and d.shape==(N,N) and d.count==6,'vegetation grid');m=d.read();need(np.isin(m,[0,1]).all(),'binary channels');c,l,u,signal,support,measured=m.astype(bool)
 with rasterio.open(a.candidate/'vegetation_height_candidates_50cm.tif') as d:
  need(d.crs.to_epsg()==28992 and d.transform==TR and d.shape==(N,N) and d.count==2,'height grid');ht,dist=d.read()
 # Recompute exclusion independently using archived geographic masks.
 from rasterio.io import MemoryFile
 with MemoryFile(zz['R07K'].read('layers/central_geographic_masks_50cm.tif')) as mem:
  with mem.open() as d:
   need(d.crs.to_epsg()==28992 and d.transform==TR,'prior masks grid');g=d.read().astype(bool)
 forbid=ndi.binary_dilation(g[4]|g[5]|g[6],iterations=3)|g[0]
 need(not ((c|l)&forbid).any(),'candidate intersects excluded mask');need(not (c&l).any() and not ((c|l)&u).any() and np.array_equal(c|l|u,signal),'independent class accounting');need(np.array_equal(np.isfinite(ht),c|l) and np.array_equal(np.isfinite(dist),c|l),'height validity');need(np.all((ht[c]>=2.5)&(ht[c]<=40)) and np.all((ht[l]>=-.5)&(ht[l]<2.5)) and np.all(dist[c|l]<=3) and np.all(dist[measured&(c|l)]==0),'height bounds')
 rgb=np.array(Image.open(a.candidate/'vegetation_candidates_rgb.png'));need(np.array_equal(rgb,np.moveaxis(m[:3],0,-1)*255),'RGB channel exact');labels,n=ndi.label(c,structure=np.ones((3,3)));size=np.bincount(labels.ravel());need(size[1:].min()>=12,'component size')
 records=json.load(gzip.open(a.candidate/'canopy_components.json.gz','rt'))['records'];need(len(records)==n and len({q['component_id'] for q in records})==n,'unique components');need(sum(q['crown_candidate_area_m2'] for q in records)==int(c.sum())*.25,'component area')
 for q in records:
  e,nn=q['rd'];col=int((e-B[0])*2);row=int((B[3]-nn)*2);i=q['component_id'];need(labels[row,col]==i and q['crown_candidate_area_m2']==size[i]*.25 and q['peak_relative_height_m']==float(ht[row,col]),'component anchor/height')
 water=json.load(gzip.open(a.candidate/'water_bank_evidence.json.gz','rt'))['objects'];prev=json.loads(gzip.decompress(zz['R07K'].read('layers/central_water_triangles.json.gz')))['objects'];need(len(water)==len(prev)==98 and {q['id'] for q in water}=={q['id'] for q in prev} and all(q['water_level_m'] is None for q in water),'water identity/no invented peil')
 j=json.loads(zz['R07J'].read('world_index.json'));i=json.loads(zz['R07I'].read('mesh_index.json'));need(i['missing_groups']==j['missing_groups'],'missing group contract')
 coarse=entry('R07J',j['coarse']['file'],j['coarse']['sha256']);cores=[]
 for q in i['cores']:
  k='R07I' if q.get('archive_scope')=='SELF' else ids[q['archive_id']];cores.append({'group':q['group'],'core':q['core'],**entry(k,q['entry'],q['sha256'])})
 need(len(cores)==104 and len({(q['group'],q['core']) for q in cores})==104,'unique core refs')
 textures=[];v=json.loads(zz['R07K'].read('validated/validation.json'))
 for q in v['textures']:
  textures.append({**entry('R07K','validated/'+q['file'],q['sha256']),**{k:q[k] for k in ('bbox_rd','pixel_m','channels','size','north_up','color_space','zero_semantics')}})
 def local(name):return {'archive':'SELF','entry':'candidate/'+name,'sha256':sha(a.candidate/name),'bytes':(a.candidate/name).stat().st_size}
 w={'schema':'cc6.geographic_world/1','base_git':BASE,'status':'CANDIDATE_PARTIAL','runtime_integration':'NOT_RUN','region_bbox_rd':[113000,481000,120000,488000],'central_bbox_rd':list(B),'origin_rd':j['rd_origin'],'axes':j['axes'],'archive_dependencies':refs,'terrain':{'coarse':coarse,'cores':cores,'missing_groups':j['missing_groups'],'unmatched_transition_length_m':j['unmatched_transition_length_m'],'status':'INCONCLUSIVE'},'materials':{'textures':textures,'status':'INCONCLUSIVE legacy coverage'},'vegetation':{'texture':{**local('vegetation_candidates_rgb.png'),'bbox_rd':B,'pixel_m':.5,'size':[N,N],'north_up':True,'channels':['canopy_candidate','low_vegetation_candidate','uncertain_signal'],'color_space':'linear data, not color'},'height':local('vegetation_height_candidates_50cm.tif'),'components':local('canopy_components.json.gz'),'status':'INCONCLUSIVE, no individual tree identity'},'buildings':{'placement':entry('R07I','building_placement_candidate.json.gz'),'status':'INCONCLUSIVE no final Y or models'},'lights':{'placement':entry('R07I','light_placement_candidates.json.gz'),'status':'INCONCLUSIVE physical identity and installation heights'},'water':{'triangles':entry('R07K','layers/central_water_triangles.json.gz'),'bank_evidence':local('water_bank_evidence.json.gz'),'renderable':False,'status':'INCONCLUSIVE peil'},'release':'R07E unchanged','local_restore_only':True}
 a.out.mkdir();dump(a.out/'geographic_world_index.json',w);report={'schema':1,'base_git':BASE,'script_sha256':sha(__file__),'input_report_sha256':sha(a.candidate/'report.json'),'environment':{'python':platform.python_version(),'numpy':np.__version__,'rasterio':rasterio.__version__},'criteria':{'candidate_hashes':'PASS','independent_grid_and_channel_accounting':'PASS','candidate_exclusions':'PASS','height_bounds':'PASS','component_anchor_identity_area':'PASS','water_identity_no_invented_level':'PASS','archive_dependency_hashes':'PASS','104_core_references':'PASS','world_index':'PASS','runtime_integration':'NOT_RUN','terrain_transition':'INCONCLUSIVE','water_level':'INCONCLUSIVE','individual_tree_accuracy':'INCONCLUSIVE','native':'NOT_RUN'},'component_count':n,'canopy_cells':int(c.sum()),'canopy_area_m2':float(c.sum()*.25),'low_vegetation_area_m2':float(l.sum()*.25),'world_index_sha256':sha(a.out/'geographic_world_index.json'),'archive_count':len(zz),'elapsed_s':time.monotonic()-t};dump(a.out/'validation.json',report);print(json.dumps(report,indent=2),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();[p.add_argument('--'+x,type=P.Path,required=True) for x in ('candidate','archives','out')];run(p.parse_args())
