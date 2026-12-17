"""Independent serialized GLB checks; no Blender or GPU needed."""
import json, struct, hashlib, sys, io
from pathlib import Path
from collections import Counter
import numpy as np
from PIL import Image
src,out=map(Path,sys.argv[1:])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):
    data=p.read_bytes()
    assert struct.unpack_from('<4sII',data)==(b'glTF',2,len(data))
    n,t=struct.unpack_from('<I4s',data,12);assert t==b'JSON'
    j=json.loads(data[20:20+n]);size,typ=struct.unpack_from('<I4s',data,20+n);assert typ==b'BIN\0'
    return j,data[28+n:28+n+size]
def accessor(j,b,i):
    a=j['accessors'][i];v=j['bufferViews'][a['bufferView']]
    dt=np.dtype({5126:'<f4',5125:'<u4',5123:'<u2',5121:'u1'}[a['componentType']])
    k={'SCALAR':1,'VEC2':2,'VEC3':3}[a['type']]
    start=v.get('byteOffset',0)+a.get('byteOffset',0)
    arr=np.ndarray((a['count'],k),dtype=dt,buffer=b,offset=start,strides=(v.get('byteStride',k*dt.itemsize),dt.itemsize))
    assert np.isfinite(arr).all()
    return arr
def geometry(j,b,new):
    result={};ts=Counter()
    assert len(j['scenes'])==1 and len(j['nodes'])==len(j['meshes'])==118
    assert set(j['scenes'][0]['nodes'])==set(range(118))
    for node in j['nodes']:
        assert not any(k in node for k in ('rotation','scale','matrix','children'))
        key=node['extras']['bgt_id'];assert key not in result
        tris=[]
        for prim in j['meshes'][node['mesh']]['primitives']:
            assert prim.get('mode',4)==4
            at=prim['attributes'];pos=accessor(j,b,at['POSITION']).astype('float64')
            idx=accessor(j,b,prim['indices']).ravel() if 'indices' in prim else np.arange(len(pos))
            assert len(idx)%3==0 and idx.max()<len(pos)
            xyz=pos+np.asarray(node['translation'])
            norm=accessor(j,b,at['NORMAL']);assert len(norm)==len(pos)
            t=xyz[idx].reshape(-1,3,3)
            assert np.all(np.linalg.norm(np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]),axis=1)>1e-10)
            # Round only local coordinates; glTF node translations are checked independently.
            def canonical(tr):
                vv=[tuple(np.round(v,5)) for v in tr]
                return min(tuple(vv[i:]+vv[:i]) for i in range(3))
            tris.extend(canonical(tr) for tr in pos[idx].reshape(-1,3,3))
            if new:
                uv=accessor(j,b,at['TEXCOORD_0']);assert len(uv)==len(pos)
                mat=j['materials'][prim['material']]['name'];ts[mat]+=len(t)
                if mat=='C roof':
                    expected=np.column_stack(((xyz[:,0]+116736.927-115500)/250,(xyz[:,2]-484336.787+484500)/250))
                    assert np.max(np.abs(uv-expected))<.00001
                if mat.startswith('C wall'):assert np.ptp(uv[:,0])>0 and np.ptp(uv[:,1])>0
        result[key]=(node['translation'],node['extras'],Counter(tris))
    return result,ts
old=src/'C_fixture_buildings.glb';new=out/'C_fixture_materials.glb'
a,x=load(old);b,y=load(new)
g1,_=geometry(a,x,False);g2,ts=geometry(b,y,True)
assert g1==g2,'geometry, node translations or provenance changed'
assert sum(ts.values())==22556 and len(b['materials'])==4 and len(b['textures'])==len(b['images'])==5
images=[]
for im in b['images']:
    v=b['bufferViews'][im['bufferView']];payload=y[v.get('byteOffset',0):v.get('byteOffset',0)+v['byteLength']]
    img=Image.open(io.BytesIO(payload));img.load()
    expected=Image.open(out/(im['name']+'.png')).convert('RGB')
    assert np.array_equal(np.asarray(img.convert('RGB')),np.asarray(expected))
    assert img.size in [(250,250),(512,512)]
    images.append({'name':im.get('name'),'size':img.size,'sha256':hashlib.sha256(payload).hexdigest(),'bytes':len(payload)})
for m in b['materials']:
    if m['name'].startswith('C wall'):
        assert m['emissiveFactor']==[1,1,1]
        for ref in [m['emissiveTexture'],m['pbrMetallicRoughness']['baseColorTexture']]:
            assert 0<=b['textures'][ref['index']]['source']<5
        v=b['bufferViews'][b['images'][b['textures'][m['emissiveTexture']['index']]['source']]['bufferView']]
        image=np.array(Image.open(io.BytesIO(y[v.get('byteOffset',0):v.get('byteOffset',0)+v['byteLength']])).convert('RGB'))
        assert 0<np.count_nonzero(image.max(axis=2))<image.shape[0]*image.shape[1]/2
report={'status':'PASS','source':{'sha256':sha(old),'bytes':old.stat().st_size},'output':{'sha256':sha(new),'bytes':new.stat().st_size},'triangles':sum(ts.values()),'buildings':len(g2),'surfaces':dict(ts),'images':images,'estimated_rgba8_mip_bytes':round(sum(im['size'][0]*im['size'][1]*4*4/3 for im in images)),'checks':{'geometry_and_provenance':'PASS exact triangle multiset rounded 5 decimals local, translations and extras identical','texture_and_uv':'PASS finite UV, roof registration, embedded PNG decode and emissive range','native_webgpu':'NOT_RUN','visual':'NOT_RUN','ground_height_boundary':'INCONCLUSIVE'}}
(out/'validation.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
