#!/usr/bin/python3
"""Independent readback, not native or visual acceptance."""
from pathlib import Path
import json,sys,zipfile,hashlib
import numpy as np
from region_transition_r07j import glb,read,sha,area2,need
from osgeo import gdal
gdal.UseExceptions()
def validate(p):
 z=zipfile.ZipFile(p);need(z.testzip() is None and sorted(z.namelist())==['instances.json','report.json','world.glb'],'members')
 r=json.loads(z.read('report.json'));cfg=json.loads((Path(__file__).resolve().parents[1]/'config/world_r08.json').read_bytes())
 need(r['script_sha']==sha(Path(__file__).with_name('world_r08.py').read_bytes()) and r['config_sha']==sha(json.dumps(cfg,sort_keys=True,separators=(',',':')).encode()),'source hashes')
 for name,spec in r['files'].items():
  b=z.read(name);need(sha(b)==spec['sha256'] and len(b)==spec['bytes'],'member hash')
 j,b=glb(z.read('world.glb'));need(len(j['buffers'])==1 and j['buffers'][0]['byteLength']==len(b) and 'uri' not in j['buffers'][0],'binary')
 need(j['scenes'][0]['nodes']==list(range(7)) and len(j['meshes'])==7,'layers')
 total=0.;sizes=[];layers={};bounds=[]
 for n,m in enumerate(j['meshes']):
  a=m['primitives'][0];name=m['name'];need(a['material']==n==j['nodes'][n]['mesh'] and name==j['nodes'][n]['name'],'binding')
  v=read(j,b,a['attributes']['POSITION']);f=read(j,b,a['indices']).reshape(-1,3)
  need(f.max()<len(v) and np.isfinite(v).all() and len(f)==r['triangles'][name] and np.abs(v[:,1]).max()<200,'mesh '+name)
  if name in ('central','region','water'):
   ar=area2(v,f);need((ar>0).all(),'winding');total+=ar.sum()/2
   if name=='region':bounds=np.stack([v.min(0),v.max(0)])[:,[0,2]]
  if name in ('central','region'):
   uv=read(j,b,a['attributes']['TEXCOORD_0']);need(len(uv)==len(v) and np.isfinite(uv).all() and uv.min()>-.001 and uv.max()<1.001,'UV')
   mat=j['materials'][n]['pbrMetallicRoughness'];im=j['images'][j['textures'][mat['baseColorTexture']['index']]['source']]
   q=j['bufferViews'][im['bufferView']];pos=q['byteOffset'];gdal.FileFromMemBuffer('/vsimem/image',b[pos:pos+q['byteLength']])
   img=gdal.Open('/vsimem/image').ReadAsArray();gdal.Unlink('/vsimem/image')
   need(img.shape[0]==3 and img.std()>3,'texture');sizes.append(img.shape[1])
  layers[name]=len(f)
 need(abs(total-49e6)<1 and np.allclose(np.diff(bounds,axis=0),7000,rtol=0,atol=.001) and sizes==[3500,2400],'extent')
 obj=json.loads(z.read('instances.json'))
 for kind,items in obj.items():
  need(len(set(x[0] for x in items))==len(items),'duplicate IDs '+kind)
  if kind=='buildings':need(len(items)==r['buildings']['count'],'building instances');continue
  need(len(items)==r['placements']['counts'][kind],'instance count')
  v=np.concatenate([a[1] for a in items]) if kind=='lines' else np.array([a[1:4] for a in items])
  need(np.isfinite(v).all() and (v[:,[0,2]]>=bounds[0]-.001).all() and (v[:,[0,2]]<=bounds[1]+.001).all(),'bounds '+kind)
 t=r['terrain'];need(t['cores']==104 and t['tiles']==49 and len(r['patch_triangles'])==10 and t['nonmanifold_projected_edges']==t['other_unpaired_m']==0,'ownership')
 need(len(r['water']['objects'])==98 and not t['bank_vertices_below_estimate'],'banks')
 print(json.dumps(dict(package=sha(p.read_bytes()),readback='PASS',faces=sum(layers.values()),layers=layers,area_m2=total,texture_sizes=sizes,vertical_seams='INCONCLUSIVE',native='NOT_RUN')))
if __name__=='__main__':validate(Path(sys.argv[1]))
