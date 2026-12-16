#!/usr/bin/env python3
"""Independent glTF binary readback; no renderer or trimesh importer."""
import argparse,hashlib,io,json,pathlib as P,struct
import numpy as np
from PIL import Image
ORIGIN=(116736.927,484336.787)
def need(ok,msg):
 if not ok:raise ValueError(msg)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(path):
 raw=path.read_bytes();magic,version,total=struct.unpack_from('<4sII',raw);need((magic,version,total)==(b'glTF',2,len(raw)),'GLB header');n,typ=struct.unpack_from('<I4s',raw,12);need(typ==b'JSON','JSON chunk');j=json.loads(raw[20:20+n]);size,typ=struct.unpack_from('<I4s',raw,20+n);need(typ==b'BIN\0' and 28+n+size==len(raw),'BIN chunk');data=raw[28+n:]
 def view(i):
  q=j['bufferViews'][i];need(q['buffer']==0 and 'byteStride' not in q,'unsupported interleave');return data[q.get('byteOffset',0):q.get('byteOffset',0)+q['byteLength']]
 def acc(i,t,c):
  q=j['accessors'][i];need(q['type']==t and q['componentType']==c and not q.get('sparse'),'accessor format');k={'SCALAR':1,'VEC2':2,'VEC3':3}[t];return np.frombuffer(view(q['bufferView']),dtype={5125:'<u4',5126:'<f4'}[c],count=q['count']*k,offset=q.get('byteOffset',0)).reshape(-1,k)
 p=j['meshes'][0]['primitives'][0];need(p['mode']==4,'primitive type');v=acc(p['attributes']['POSITION'],'VEC3',5126);uv=acc(p['attributes']['TEXCOORD_0'],'VEC2',5126);f=acc(p['indices'],'SCALAR',5125).reshape(-1,3);q=j['materials'][p['material']]['pbrMetallicRoughness']['baseColorTexture']['index'];im=j['images'][j['textures'][q]['source']];img=np.array(Image.open(io.BytesIO(view(im['bufferView']))).convert('RGB'));return v,uv,f,img

def validate(root):
 r=json.loads((root/'report.json').read_text());need(r['status']=='PASS' and all(sha(root/k)==v for k,v in r['outputs'].items()),'report/output identity');b=r['bbox_rd'];mx=(b[0]+b[2])/2;my=(b[1]+b[3])/2;cores={'SW':(b[0],b[1],mx,my),'SE':(mx,b[1],b[2],my),'NW':(b[0],my,mx,b[3]),'NE':(mx,my,b[2],b[3])};image=np.array(Image.open(root/'rgb.png').convert('RGB'));edges={};stats={}
 for k,c in cores.items():
  v,uv,f,img=read(root/(k+'.glb'));need(f.max()<len(v) and np.isfinite(v).all() and np.isfinite(uv).all(),'finite/indices');need(np.array_equal(img,image),'texture equality');vv=v.astype(float);cross=np.cross(vv[f[:,1]]-vv[f[:,0]],vv[f[:,2]]-vv[f[:,0]])[:,1];need((cross>0).all(),'winding/degenerate');expected=np.column_stack([(vv[:,0]+ORIGIN[0]-b[0])/(b[2]-b[0]),(b[3]-ORIGIN[1]+vv[:,2])/(b[3]-b[1])]);err=float(np.max(np.abs(uv-expected)));need(err<=1e-6,'glTF UV orientation');e=np.sort(np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]),axis=1);e,count=np.unique(e,axis=0,return_counts=True);need(count.max()<=2,'nonmanifold');boundary=e[count==1];edges[k]={}
  for name,axis,val in [('west',0,c[0]-ORIGIN[0]),('east',0,c[2]-ORIGIN[0]),('south',2,ORIGIN[1]-c[1]),('north',2,ORIGIN[1]-c[3])]:
   at=np.float32(val);s=boundary[np.all(v[boundary,axis]==at,axis=1)];ids=np.flatnonzero(v[:,axis]==at);edges[k][name]={'segments':sorted(tuple(sorted(tuple(map(float,v[i])) for i in p)) for p in s),'vertices':sorted(tuple(map(float,v[i])) for i in ids),'uv':sorted(tuple(map(float,(*v[i],*uv[i]))) for i in ids)}
  stats[k]={'faces':len(f),'uv_orientation_error':err,'texture_pixels_exact':True}
 for i,ei,j,ej in [('SW','east','SE','west'),('NW','east','NE','west'),('SW','north','NW','south'),('SE','north','NE','south')]:need(edges[i][ei]==edges[j][ej],'independent seam xyz/UV mismatch')
 return {'status':'PASS','input_report_sha256':sha(root/'report.json'),'validator_sha256':sha(P.Path(__file__)),'mesh':stats,'seams_xyz_uv_exact':4,'scope':'GLB binary readback; not visual or regional acceptance'}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('group',type=P.Path);p.add_argument('report',type=P.Path);a=p.parse_args();r=validate(a.group);withfile=a.report.open('x');json.dump(r,withfile,indent=2);withfile.close();print(json.dumps(r,indent=2))
