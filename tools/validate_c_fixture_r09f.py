"""Independent serialized GLB and reference-crop validator."""
import argparse,collections,hashlib,json,math,struct
from pathlib import Path
import numpy as np
from osgeo import gdal
gdal.UseExceptions()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('folder',type=Path);a=p.parse_args();d=a.folder
 r=json.loads((d/'report.json').read_text())
 for n,f in r['outputs'].items():
  assert (d/n).stat().st_size==f['bytes'] and sha(d/n)==f['sha256'],n
 raw=(d/'C_fixture_buildings.glb').read_bytes()
 assert struct.unpack_from('<4sII',raw)==(b'glTF',2,len(raw))
 n,typ=struct.unpack_from('<I4s',raw,12);assert typ==b'JSON'
 doc=json.loads(raw[20:20+n]);size,typ=struct.unpack_from('<I4s',raw,20+n);assert typ==b'BIN\0'
 binary=raw[28+n:];assert len(binary)==size and doc['buffers'][0]['byteLength']<=size
 assert len(doc['nodes'])==len(doc['meshes'])==r['built_count']
 expected={x['bgt_id']:x for x in r['buildings']};actual=set();tris=0;bad_edges=0;degenerate=0;bad_normal=0;area_errors=[];min_y=1e6;max_y=-1e6
 b=r['bbox_rd'];o=r['origin_rd'];tol=.001
 for node in doc['nodes']:
  k=node['name'];assert k not in actual and k in expected
  actual.add(k);meta=expected[k];edge=collections.defaultdict(lambda:[0,0]);roof_area=0;ct=0
  for prim in doc['meshes'][node['mesh']]['primitives']:
   assert prim['mode']==4
   def read(name):
    x=doc['accessors'][prim['attributes'][name]];v=doc['bufferViews'][x['bufferView']]
    assert x['type']=='VEC3' and x['componentType']==5126 and x['count']%3==0
    off=v['byteOffset']+x.get('byteOffset',0);assert x['count']*12<=v['byteLength'] and off+x['count']*12<=len(binary)
    a=np.frombuffer(binary,dtype='<f4',count=x['count']*3,offset=off).reshape(-1,3)
    assert np.isfinite(a).all() and np.allclose(a.min(0),x['min'],atol=1e-6) and np.allclose(a.max(0),x['max'],atol=1e-6)
    return a
   pos=read('POSITION').astype('float64').reshape(-1,3,3);norm=read('NORMAL').reshape(-1,3,3);assert len(pos)==len(norm)
   q=pos.reshape(-1,3)+np.asarray(node.get('translation',[0,0,0]));assert q[:,0].min()+o[0]>=b[0]-tol and q[:,0].max()+o[0]<=b[2]+tol and o[1]-q[:,2].max()>=b[1]-tol and o[1]-q[:,2].min()<=b[3]+tol
   lo=meta['height']['base_y'];hi=meta['height']['roof_y'];assert abs(q[:,1].min()-lo)<tol or abs(q[:,1].min()-hi)<tol
   assert np.all(np.isclose(q[:,1],lo,atol=tol)|np.isclose(q[:,1],hi,atol=tol))
   min_y=min(min_y,q[:,1].min());max_y=max(max_y,q[:,1].max())
   cross=np.cross(pos[:,1]-pos[:,0],pos[:,2]-pos[:,0]);length=np.linalg.norm(cross,axis=1)
   degenerate+=int((length<1e-9).sum())
   valid=length>1e-9
   direction=cross[valid]/length[valid,None];bad_normal+=int((np.sum(direction*norm[valid,0],axis=1)<.999).sum())
   if prim['material']==0:roof_area+=float(length.sum()/2);assert (cross[:,1]>0).all()
   for tri in pos:
    v=[tuple(x) for x in tri]
    for x,y in zip(v,v[1:]+v[:1]):
     kedge=tuple(sorted((x,y)));edge[kedge][0]+=1;edge[kedge][1]+=1 if x<y else -1
   ct+=len(pos)
  bad_edges+=sum(n!=2 or s!=0 for n,s in edge.values());assert ct==meta['triangle_count'];tris+=ct
  area_errors.append(abs(roof_area-meta['clipped_area_m2']))
  assert area_errors[-1]<max(.02,meta['clipped_area_m2']*.0002),(k,area_errors[-1],meta['clipped_area_m2'])
 assert actual==set(expected) and tris==r['triangles']
 assert not (bad_edges or degenerate or bad_normal),(bad_edges,degenerate,bad_normal)
 masks={}
 for kind,dims,bands in [('RGB',(250,250),3),('DTM',(500,500),2),('DSM',(500,500),2)]:
  ds=gdal.Open(str(d/(kind+'_reference.tif')))
  assert (ds.RasterXSize,ds.RasterYSize)==dims and ds.RasterCount==bands
  gt=ds.GetGeoTransform();assert gt[0]==b[0] and gt[3]==b[3]
  if kind!='RGB':
   x=ds.GetRasterBand(1).ReadAsArray();m=ds.GetRasterBand(2).ReadAsArray();ok=np.isfinite(m)&(m==1)
   assert np.array_equal(ok,np.isfinite(x));masks[kind]={'valid':int(ok.sum()),'total':int(ok.size),'valid_fraction':float(ok.mean())}
 out={'status':'PASS','nodes':len(actual),'triangles':tris,'bad_edges':bad_edges,'degenerate_triangles':degenerate,'normal_mismatches':bad_normal,'max_roof_area_error_m2':max(area_errors),'serialized_bounds_y':[min_y,max_y],'source_crop_masks':masks,'scope':'GLB structure/geometry and source crops only; no native visual, height truth or production'}
 print(json.dumps(out,indent=2))
if __name__=='__main__':main()
