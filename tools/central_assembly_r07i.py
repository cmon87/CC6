#!/usr/bin/env python3
"""Read verified central products; reuse R07G patches, repair only safe seams,
project independent placement records on candidate land. No new source or model.
"""
import argparse, gzip, hashlib, json, math, pathlib as P, tempfile, zipfile, platform, sys
import numpy as np
import shapely
from shapely.geometry import box
from reconcile_region_r07g import Mesh, CORES, ORIGIN, HEIGHT_LIMIT, sha, need, horizontal, group_edge
BASE='cc1a78d0f46e8bf3cf44c3d5b2860bcbed571df1'
PINS={'index':'7aa738ebb1d0d5eceec6ac4c8e057d345ddc0b5031085adcdbc02289b28a498f','batch':'42179a7ade3c21309448488c2969d98e30813f1fe6032eb4d46d1491d74788a2','audit':'ddae404b3199ecd9e62b15ac7913ff726335ceb494139055e3b2a56c678c8248','old':'0b46c9f849390b075e3a2851252b7704862ab0c8cc822ba2564f11b3cc526e25','inventory':'1b1b332acbb98bc5e33414d7d4795a9f688099de20fdf7420b4ec0e96776da79','ams':'12f6481713f2d0acc8c723a156d6d859bd24593db1d6bbef5955fc3fd5c068ff','bgt':'62f7fabda9881823e2faeff1df1c9a9c56b92e28b635a385402be18b4b917f64','manifest':'87ecd98518d81e089fc5fb9af7c6352859925e7a423fcd02506df745e78ffda4','bag':'f55669c058e42e898b42b2aca1e095848bf3d2978696d1237015bb8a1eaecf65'}
BOX=(113000,481000,120000,488000)
OLD_ARCHIVE='1VwUNUXd05eSbJQWqInrEVgw_CrmzTmj-'; NEW_ARCHIVE='1vmcO3Yh5yhs2rdInlddu0TpPk0waX1Cb'
def read(p):return json.loads(P.Path(p).read_text())
def gz(p):return json.load(gzip.open(p,'rt'))
def write(p,x):P.Path(p).write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')
def gwrite(p,x):P.Path(p).write_bytes(gzip.compress(json.dumps(x,separators=(',',':'),allow_nan=False).encode(),mtime=0))
def hashbytes(x):return hashlib.sha256(x).hexdigest()
def edge_pair(meshes,e):
 sa,sb=('east','west') if e['axis']=='x' else ('north','south')
 return group_edge(meshes,e['a'],sa,e['rd']),group_edge(meshes,e['b'],sb,e['rd'])
def exact_internals(meshes,index,groups):
 count=0
 for g in groups:
  x0,y0,x1,y1=index['jobs'][g]['bbox_rd'];x=(x0+x1)/2-ORIGIN[0];z=ORIGIN[1]-(y0+y1)/2
  for a,b,axis,val in [('SW','SE',0,x),('NW','NE',0,x),('SW','NW',2,z),('SE','NE',2,z)]:
   need(meshes[g,a].edge(axis,val)==meshes[g,b].edge(axis,val),'internal core seam '+g);count+=1
 return count

def project(meshes, records):
 # Each source record retains its distinct identity. No physical lamp fusion.
 groups={g for g,c in meshes}; points={}; out={}
 for key,rd,level in records:
  need(key not in out,'duplicate point identity');out[key]={'terrain_candidate_y_m':None,'terrain_support':'NOT_RUN'}
  if level not in (0,None):out[key]['terrain_support']='DEFERRED_RELATIVE_LEVEL';continue
  e,n=rd;x=e-ORIGIN[0];z=ORIGIN[1]-n
  g=f'{math.floor(e/200)*200}_{math.floor(n/200)*200}'
  if g not in groups:out[key]['terrain_support']='DEFERRED_GROUP';continue
  # Exact group-boundary points require all applicable existing groups.
  gs={g};ge,gn=map(int,g.split('_'))
  if e==ge:gs|={f'{ge-200}_{gn}'}
  if n==gn:gs|={f'{int(s.split("_")[0])}_{gn-200}' for s in list(gs)}
  if not gs<=groups:out[key]['terrain_support']='DEFERRED_GROUP_BOUNDARY';continue
  for gg in gs:points.setdefault(gg,[]).append((key,x,z))
 hits={}
 for g,rs in points.items():
  xy=np.array([(x,z) for _,x,z in rs],dtype=float);p=shapely.points(xy)
  for core in CORES:
   m=meshes[g,core];tri=m.v[m.f].astype(float);polys=shapely.polygons(tri[:,:,[0,2]]);tree=shapely.STRtree(polys)
   pp,tt=tree.query(p,predicate='intersects')
   for pi,ti in zip(pp,tt):
    a,b,c=tri[ti];v=b[[0,2]]-a[[0,2]];w=c[[0,2]]-a[[0,2]];q=xy[pi]-a[[0,2]];det=v[0]*w[1]-v[1]*w[0];need(det!=0,'degenerate triangle');u=(q[0]*w[1]-q[1]*w[0])/det;t=(v[0]*q[1]-v[1]*q[0])/det;need(min(u,t,1-u-t)>=-1e-8,'barycentric point outside');h=a[1]+u*(b[1]-a[1])+t*(c[1]-a[1]);hits.setdefault(rs[pi][0],[]).append((float(h),g,core))
 for key,rs in hits.items():
  ys=[r[0] for r in rs]
  if max(ys)-min(ys)>HEIGHT_LIMIT:out[key]['terrain_support']='INCONCLUSIVE_MULTIPLE_HEIGHTS';continue
  h,g,c=sorted(rs,key=lambda t:(t[1],t[2]))[0];out[key]={'terrain_candidate_y_m':h,'terrain_support':'CANDIDATE_MESH_INTERPOLATION','terrain_group':g,'terrain_core':c}
 for key,rs in out.items():
  if rs['terrain_support']=='NOT_RUN':rs['terrain_support']='DEFERRED_NO_LAND_TRIANGLE'
 return out

def main():
 p=argparse.ArgumentParser();[p.add_argument('--'+k,type=P.Path,required=True) for k in PINS];p.add_argument('--groups',type=P.Path,required=True);p.add_argument('--cache',type=P.Path,required=True);p.add_argument('--out',type=P.Path,required=True);a=p.parse_args()
 need(not a.out.exists(),'immutable destination');need(sha(sys.modules['reconcile_region_r07g'].__file__)=='721752a804740f868af2dcec4745c29f8ecbea3ad577409d262695506a5782a6','helper identity');need(all(sha(getattr(a,k))==h for k,h in PINS.items()),'pinned source identity')
 index=gz(a.index);batch=read(a.batch);audit=read(a.audit);inv=gz(a.inventory);ams=gz(a.ams);bgt=gz(a.bgt);old_manifest=read(a.manifest)
 need(index['origin_rd']==inv['origin_rd']==list(ORIGIN),'origin');need(ams['bbox_rd']==bgt['bbox_rd']==list(BOX) and ams['crs']=='EPSG:28992' and ams['source_sha256']==bgt['amsterdam_source_sha256'],'light source contract')
 need(len(inv['features'])==1333 and len(ams['records'])==5291 and len(bgt['candidates'])==35366,'input counts')
 selected=sorted(g for g,r in batch['groups'].items() if r['status']=='PASS');need(len(selected)==26,'group count')
 a.out.mkdir(parents=True,exist_ok=False);temp=tempfile.TemporaryDirectory();tmp=P.Path(temp.name);meshes={};refs={};origin_hash={};old_used=0;old_rep=None
 with zipfile.ZipFile(a.old) as z:
  old_rep=json.loads(z.read('reconciled_final/report.json'));need(old_rep['status']=='PASS','R07G proof');old_changes={(x['group'],x['core']):x for x in old_rep['changes']}
  for g in selected:
   root=a.groups/g;r=read(root/'report.json');need(sha(root/'report.json')==batch['groups'][g]['report_sha256'] and r['status']=='PASS' and r['bbox_rd']==index['jobs'][g]['bbox_rd'],'group receipt');need(all(sha(root/k)==v for k,v in r['outputs'].items()),'group output hash')
   for c in CORES:
    path=root/(c+'.glb');m=Mesh(path);h=sha(path);origin_hash[g,c]=h;ref={'group':g,'core':c,'original_sha256':h,'sha256':h,'source':'R07H','archive_id':NEW_ARCHIVE,'entry':f'groups/{g}/{c}.glb'}
    if (g,c) in old_changes:
     rec=old_changes[g,c];entry=f'reconciled_final/{g}/{c}.glb';raw=z.read(entry);need(hashbytes(raw)==rec['sha256'],'R07G mesh hash');f=tmp/(g+'_'+c+'.glb');f.write_bytes(raw);m0=Mesh(f);need(np.array_equal(m0.v[:,[0,2]],m.v[:,[0,2]]) and np.array_equal(m0.f,m.f) and np.max(np.abs(m0.v[:,1]-m.v[:,1]))<=HEIGHT_LIMIT,'old reconciliation scope');ys=m0.v[:,1].copy();m0.v[:,1]=m.v[:,1];need(m0.bin==m.bin,'old binary nonheight change');m0.v[:,1]=ys;m=m0;ref.update(source='R07G',archive_id=OLD_ARCHIVE,entry=entry,sha256=rec['sha256']);old_used+=1
    else:need(batch['groups'][g]['mode']=='produced','missing reused proof')
    refs[g,c]=ref;meshes[g,c]=m
 print('Verified',len(meshes),'cores; reused',old_used,'R07G reconciled cores',flush=True)
 links=[e for e in index['shared_group_edges'] if e['a'] in selected and e['b'] in selected];need(len(links)==31,'adjacent pairs')
 blocked=set();safe=[];conflict=[];shared={}
 for e in links:
  a1,b1=edge_pair(meshes,e);va,ea=horizontal(a1);vb,eb=horizontal(b1);need(va.keys()==vb.keys() and ea==eb,'horizontal topology conflict');delta=max((abs(va[k]-vb[k]) for k in va),default=0)
  if delta>HEIGHT_LIMIT:blocked.update(va);conflict.append((e,a1,b1,delta));continue
  safe.append(e)
  for k in va:
   row=shared.setdefault(k,{})
   for g,y in [(e['a'],va[k]),(e['b'],vb[k])]:
    need(g not in row or row[g]==y,'same group inconsistent height');row[g]=y
 targets={}
 for k,row in shared.items():
  if max(row.values())==min(row.values()):continue
  need(k not in blocked and max(row.values())-min(row.values())<=HEIGHT_LIMIT,'unsafe reconciliation vertex');targets[k]=row[sorted(row)[0]]
 changed=0;patches=[]
 for (g,c),m in meshes.items():
  before=m.v.copy();n=0
  for i,(x,y,z) in enumerate(before.tolist()):
   target=targets.get((x,z))
   if target is not None and g in shared[x,z] and y!=target:
    need(abs(target-y)<=HEIGHT_LIMIT,'delta');m.v[i,1]=target;n+=1
  if not n:continue
  pp=a.out/'patches'/g/(c+'.glb');pp.parent.mkdir(parents=True,exist_ok=True);m.save(pp);v=Mesh(pp);need(np.array_equal(m.v,v.v) and np.array_equal(m.f,v.f) and np.array_equal(before[:,[0,2]],v.v[:,[0,2]]),'patch readback');y=v.v[:,1].copy();v.v[:,1]=before[:,1];orig=Mesh(m.path);need(v.bin==orig.bin,'non-Y patch bytes');v.v[:,1]=y;meshes[g,c]=v
  refs[g,c].update(source='R07I_PATCH',archive_scope='SELF',archive_id=None,entry=str(pp.relative_to(a.out)),previous_archive_id=refs[g,c]['archive_id'],previous_entry=refs[g,c]['entry'],previous_sha256=refs[g,c]['sha256'],sha256=sha(pp));patches.append({'group':g,'core':c,'count':n,'sha256':sha(pp),'max_delta_m':float(np.max(np.abs(before[:,1]-v.v[:,1])))});changed+=n
 for e in safe:need(edge_pair(meshes,e)[0]==edge_pair(meshes,e)[1],'post repair seam')
 for e,x,y,delta in conflict:need(edge_pair(meshes,e)==(x,y),'unresolved seam modified')
 internal=exact_internals(meshes,index,selected)
 print('Exact seams',len(safe),'unresolved',len(conflict),'new vertex changes',changed,flush=True)
 zone=box(*inv['bbox_rd']);records=[];ids=set();lights=[]
 for f in inv['features']:
  v=f['properties'];key='building:'+f['id'];need(key not in ids,'duplicate building');ids.add(key);records.append((key,v['anchor_rd'],v['relative_level']))
 for r in ams['records']:
  f=r['source_feature'];rd=f['geometry']['coordinates'];need(f['geometry']['type']=='Point' and len(rd)==2,'AMS point');
  if not zone.covers(shapely.Point(*rd)):continue
  key='ams:'+r['cc6_id'];records.append((key,rd,None));lights.append({'id':key,'source':'Amsterdam','rd':rd,'source_record_id':r['cc6_id'],'source_feature_id':f['id'],'relative_level':None,'physical_light_identity':'UNVERIFIED'})
 for r in bgt['candidates']:
  rd=r['rd'];
  if not zone.covers(shapely.Point(*rd)):continue
  key='bgt:'+r['bgt_layer']+':'+r['lokaal_id'];records.append((key,rd,r['relatieve_hoogteligging']));lights.append({'id':key,'source':'BGT_CANDIDATE','rd':rd,'source_record_id':r['lokaal_id'],'relative_level':r['relatieve_hoogteligging'],'type':r['type'],'nearest_ams_cc6_id':r['nearest_ams_cc6_id'],'distance_m':r['distance_m'],'physical_light_identity':'UNVERIFIED_NOT_FUSED'})
 heights=project(meshes,records)
 # Keep prior accepted geometry, coordinates and all existing null fields; only add candidate terrain observations.
 for f in inv['features']:f['properties'].update(heights['building:'+f['id']])
 for r in lights:r.update(heights[r['id']],local_xz_m=[r['rd'][0]-ORIGIN[0],ORIGIN[1]-r['rd'][1]])
 # Recovered older 3DBAG cache: verify actual bytes; no assumed vertical datum or object ID join.
 selected_old=[];skip={str(x['id']).split('.')[-1]:x['reason'] for x in old_manifest['skipped']};bag_ids={f['properties']['bag_pand_id_registered_by_bgt'] for f in inv['features']};skipped=sorted(bag_ids&set(skip))
 for t in old_manifest['tiles']:
  if box(*t['bbox']).intersection(zone).area<=0:continue
  f=t['files']['12'];p=a.cache/P.Path(f['file']).name;need(sha(p)==f['sha256'] and p.stat().st_size==f['bytes']==40*f['triangles'],'legacy cache identity');selected_old.append({'id':t['id'],'bbox_rd':t['bbox'],'file':f['file'],'sha256':f['sha256'],'bytes':f['bytes'],'triangles':f['triangles']})
 need(len(selected_old)==17,'legacy cache selected count');bagrows=[json.loads(line) for line in a.bag.read_text().splitlines() if line.strip()];bagmatches=sorted(bag_ids&{str(r['p']['identificatie']) for r in bagrows})
 def counts(xs):
  from collections import Counter
  return dict(Counter(x['terrain_support'] for x in xs))
 gwrite(a.out/'building_placement_candidate.json.gz',inv);gwrite(a.out/'light_placement_candidates.json.gz',{'schema':'cc6.light_placement_candidates/1','bbox_rd':inv['bbox_rd'],'origin_rd':list(ORIGIN),'scope':'source records only; not fused or physical count; terrain candidate only; no lamp height, model or final ground','records':lights});write(a.out/'mesh_index.json',{'schema':1,'scope':'partial central candidate, no coarse transition or full region','origin_rd':list(ORIGIN),'cores':list(refs.values()),'missing_groups':[g for g in batch['selected'] if g not in selected]})
 # Independently decode the output and preserve every previous building property.
 original=gz(a.inventory);decoded=gz(a.out/'building_placement_candidate.json.gz');added={'terrain_candidate_y_m','terrain_support','terrain_group','terrain_core'}
 need(original.keys()==decoded.keys() and len(decoded['features'])==len(original['features']),'placement count readback')
 for x,y in zip(original['features'],decoded['features']):
  need(all(x[k]==y[k] for k in x if k!='properties') and x['properties']=={k:v for k,v in y['properties'].items() if k not in added},'existing placement record changed')
 dl=gz(a.out/'light_placement_candidates.json.gz')['records'];need(dl==lights and len({r['id'] for r in dl})==len(dl),'light readback identity')
 result={'base_ref':BASE,'environment':{'python':platform.python_version(),'numpy':np.__version__,'shapely':shapely.__version__},'status':'INCONCLUSIVE','inputs':PINS,'script_sha256':sha(__file__),'scope':'central existing terrain repair and placement candidates, not full terrain or native acceptance','groups':len(selected),'cores':len(meshes),'old_cores_reused':old_used,'exact_internal_seams':internal,'exact_group_seams':len(safe),'unresolved_seams':[{'a':e['a'],'b':e['b'],'max_delta_m':d} for e,x,y,d in conflict],'patches':patches,'changed_vertices':changed,'building_placement':counts([f['properties'] for f in inv['features']]),'lights_by_source':{s:counts([r for r in lights if r['source']==s]) for s in ['Amsterdam','BGT_CANDIDATE']},'legacy_3dbag':{'manifest_sha256':PINS['manifest'],'manifest_source':old_manifest['source'],'credit':old_manifest['credit'],'verified_cache_tiles':selected_old,'triangles':sum(t['triangles'] for t in selected_old),'central_skipped_bag_ids':[{ 'id':i,'reason':skip[i]} for i in skipped],'raw_object_join':'NOT_RUN','vertical_datum':'INCONCLUSIVE'},'older_bag_jsonl':{'sha256':sha(a.bag),'rows':len(bagrows),'central_matching_ids':bagmatches,'coverage':'INCONCLUSIVE'},'criteria':{'existing_group_hashes':'PASS','unchanged_geometry_except_y':'PASS','safe_seams':'PASS','all_seams':'INCONCLUSIVE' if conflict else 'PASS','ground_projection':'CANDIDATE_ONLY','placement_readback':'PASS','bag_classification':'NOT_RUN','water_levels':'INCONCLUSIVE','coarse_transition':'NOT_RUN','native':'NOT_RUN'}}
 result['outputs']={str(p.relative_to(a.out)):sha(p) for p in a.out.rglob('*') if p.is_file()};write(a.out/'report.json',result)
 print(json.dumps({k:result[k] for k in ['groups','cores','old_cores_reused','exact_internal_seams','exact_group_seams','unresolved_seams','changed_vertices','building_placement','lights_by_source','older_bag_jsonl']},indent=2),flush=True)
if __name__=='__main__':main()
