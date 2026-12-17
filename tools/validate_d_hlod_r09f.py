"""Serialized independent D HLOD equivalence gate. No renderer."""
import argparse, collections, hashlib, json, struct
from pathlib import Path
import numpy as np
from PIL import Image
import io
def sha(x):return hashlib.sha256(x).hexdigest()
def decode(p):
    raw=p.read_bytes()
    assert struct.unpack_from('<4sII',raw)==(b'glTF',2,len(raw))
    l,t=struct.unpack_from('<I4s',raw,12);assert t==b'JSON'
    d=json.loads(raw[20:20+l]);n,t=struct.unpack_from('<I4s',raw,20+l);assert t==b'BIN\0'
    buf=raw[28+l:];assert len(buf)==n and d['buffers'][0]['byteLength']<=n
    def read(i):
        a=d['accessors'][i];v=d['bufferViews'][a['bufferView']];ct=a['count'];dim={'SCALAR':1,'VEC2':2,'VEC3':3}[a['type']]
        assert ct>0 and 'byteStride' not in v and v['buffer']==0
        off=v.get('byteOffset',0)+a.get('byteOffset',0);assert off+ct*dim*4<=v.get('byteOffset',0)+v['byteLength']<=len(buf)
        result=np.frombuffer(buf,dtype={5126:'<f4',5125:'<u4'}[a['componentType']],count=ct*dim,offset=off).reshape(ct,dim)
        assert np.isfinite(result).all() and np.array_equal(result.min(0),a['min']) and np.array_equal(result.max(0),a['max'])
        return result
    groups=collections.defaultdict(list);by_id={};vertices=tri=prims=0;bad=0;images=[]
    for im in d.get('images',[]):
        v=d['bufferViews'][im['bufferView']];o=v['byteOffset'];b=buf[o:o+v['byteLength']];Image.open(io.BytesIO(b)).verify();images.append(sha(b))
    assert d['scenes'][d['scene']]['nodes']==list(range(len(d['nodes'])))
    for node in d['nodes']:
        assert node['name'] not in by_id and 'rotation' not in node and 'scale' not in node
        info=collections.defaultdict(list)
        for p in d['meshes'][node['mesh']]['primitives']:
            assert p['mode']==4 and 0<=p['material']<len(d['materials']);prims+=1
            attrs=p['attributes'];pos=read(attrs['POSITION']);nor=read(attrs['NORMAL']);uv=read(attrs['TEXCOORD_0']) if 'TEXCOORD_0' in attrs else np.zeros((len(pos),2))
            assert len(pos)==len(nor)==len(uv);vertices+=len(pos)
            a=np.column_stack((pos.astype(np.float64)+node['translation'],nor,uv))
            if 'indices' in p:
                i=read(p['indices']).ravel();assert np.issubdtype(i.dtype,np.unsignedinteger) and i.max()<len(a);a=a[i]
            assert len(a)%3==0;tri+=len(a)//3
            q=a[:,:3].reshape(-1,3,3);cross=np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0]);length=np.linalg.norm(cross,axis=1)
            assert np.all(length>1e-9);assert np.all(np.sum(cross/length[:,None]*a[:,3:6].reshape(-1,3,3)[:,0],axis=1)>.999)
            groups[p['material']].append(a);info[p['material']].append(a)
        by_id[node['name']]={k:np.concatenate(v) for k,v in info.items()}
    return d,{k:np.concatenate(v) for k,v in groups.items()},by_id,images,dict(nodes=len(d['nodes']),primitives=prims,triangles=tri,vertex_records=vertices,bytes=len(raw),sha256=sha(raw))
def geometry_sorted(v):
    # Sort entire ordered triangles by position, preserving winding; source to D comparison uses tolerance.
    a=np.concatenate(list(v.values()))[:,:3].reshape(-1,9)
    # sort by rounded mm, then by exact; A preserves vertex order, float conversion <0.1mm.
    k=np.round(a,3)
    return a[np.lexsort(k.T[::-1])]
def compare(cpu,folder):
    ownership=json.loads((folder/'ownership.json').read_text());source=json.loads((cpu/'report.json').read_text())
    c,_,ci,_,cm=decode(cpu/'C_fixture_buildings.glb')
    a,ag,ai,at,am=decode(folder/'D_individual.glb');b,bg,bi,bt,bm=decode(folder/'D_hlod.glb')
    assert set(ag)==set(bg)=={0,1,2,3} and a['materials']==b['materials'] and a['textures']==b['textures'] and a['samplers']==b['samplers']
    assert at==bt==ownership['textures_sha256'];expected={x['bgt_id']:x for x in ownership['buildings']}
    assert set(ai)==set(ci)==set(expected) and am['nodes']==source['built_count'] and bm['nodes']==1 and bm['primitives']==4
    assert cm['triangles']==am['triangles']==bm['triangles']==source['triangles']
    for material in ag:assert np.array_equal(ag[material],bg[material]),material
    max_error=0.;roof_error=0.;srcmeta={x['bgt_id']:x for x in source['buildings']}
    for k in ai:
        # Comparison by source triangle geometry, material independent.
        u,v=geometry_sorted(ci[k]),geometry_sorted(ai[k]);assert u.shape==v.shape
        # millimetre keys may cross a rounding boundary; compare with grouping by 1 cm keys only if needed.
        if not np.allclose(u,v,rtol=0,atol=.0002):
            def sort(a):
                q=np.round(a,2);return a[np.lexsort(q.T[::-1])]
            u,v=sort(u),sort(v)
        err=float(np.max(np.abs(u-v)));assert err<.0002,(k,err);max_error=max(max_error,err)
        for m,val in ai[k].items():assert len(val)//3==expected[k]['triangles_by_material'][str(m)]
        q=ai[k][0][:,:3].reshape(-1,3,3);area=float(np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0])[:,1].sum()/2)
        err=abs(area-srcmeta[k]['clipped_area_m2']);assert err<max(.02,srcmeta[k]['clipped_area_m2']*.0002);roof_error=max(roof_error,err)
    assert bm['vertex_records']<am['vertex_records'] and bm['bytes']<am['bytes'] and bm['primitives']<am['primitives']
    return {'status':'PASS','baseline':am,'hlod':bm,'same_ordered_material_triangles':'PASS exact reconstructed attributes','source_geometry_max_error_m':max_error,'max_roof_area_error_m2':roof_error,'textures':len(at),'source_candidates':source['bbox_candidates'],'skipped':source['skipped_count'],'skipped_reasons':dict(collections.Counter(x['reason'] for x in source['skipped'])),'skipped_clipped_area_m2':sum(x.get('clipped_area_m2',0) for x in source['skipped']),'cut_boundary_edges':source['cut_boundary_edges'],'limits':'No C/D seam, absolute NAP, ground truth, native visual, GPU performance or production acceptance. No geometry simplification beyond indexing.'}
def self_test(cpu,folder):
    import tempfile,shutil
    for kind in ('index','uv'):
        with tempfile.TemporaryDirectory() as work:
            p=Path(work)
            for name in ('D_individual.glb','ownership.json'):shutil.copy(folder/name,p)
            raw=bytearray((folder/'D_hlod.glb').read_bytes());l=struct.unpack_from('<I',raw,12)[0];doc=json.loads(raw[20:20+l])
            prim=doc['meshes'][0]['primitives'][0 if kind=='index' else 1]
            a=doc['accessors'][prim['indices'] if kind=='index' else prim['attributes']['TEXCOORD_0']];v=doc['bufferViews'][a['bufferView']];o=28+l+v['byteOffset']
            if kind=='index':struct.pack_into('<I',raw,o,0xffffffff)
            else:struct.pack_into('<f',raw,o,struct.unpack_from('<f',raw,o)[0]+.001)
            (p/'D_hlod.glb').write_bytes(raw)
            try:compare(cpu,p)
            except AssertionError:continue
            raise RuntimeError('invalid '+kind+' accepted')
    return 'PASS: bad index and corrupted UV rejected'
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('cpu',type=Path);p.add_argument('folder',type=Path);p.add_argument('--self-test',action='store_true');a=p.parse_args()
    result=compare(a.cpu,a.folder)
    if a.self_test:result['negative_tests']=self_test(a.cpu,a.folder)
    print(json.dumps(result,indent=2))
