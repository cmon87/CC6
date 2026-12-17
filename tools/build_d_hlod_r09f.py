"""D HLOD comparison; no render, no live sources. Reuse CPU extrusions and C wall maps.
A: per-building, B: one 500m tile, exact triangle attrs/materials, indexed vertex reuse.
Run with system Python, NumPy/Pillow. Output directory must not exist.
"""
import argparse, hashlib, io, json, struct, zipfile
from pathlib import Path
import numpy as np
from PIL import Image

def sha(b): return hashlib.sha256(b).hexdigest()
def load(path):
    raw=path.read_bytes()
    assert struct.unpack_from('<4sII',raw)==(b'glTF',2,len(raw))
    l,t=struct.unpack_from('<I4s',raw,12);assert t==b'JSON'
    d=json.loads(raw[20:20+l]);n,t=struct.unpack_from('<I4s',raw,20+l);assert t==b'BIN\0' and n==len(raw)-28-l
    return d,raw[28+l:]
def arr(d,b,i):
    a=d['accessors'][i];v=d['bufferViews'][a['bufferView']]
    typ={'SCALAR':1,'VEC2':2,'VEC3':3}[a['type']];dt={5126:'<f4',5125:'<u4'}[a['componentType']]
    off=v.get('byteOffset',0)+a.get('byteOffset',0);size=a['count']*typ*4
    assert off+size<=len(b) and size<=v['byteLength'] and 'byteStride' not in v
    return np.frombuffer(b,dtype=dt,count=a['count']*typ,offset=off).reshape(-1,typ)
def image_maps(cpu,archive):
    assert sha(archive.read_bytes())=='a048f9d28ed915100bb02161de98f8398880f93f62a1ad46ac983e6775d6a5c5'
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        maps=[z.read(n) for n in ('wall0.png','emission0.png','wall1.png','emission1.png')]
    a=np.asarray(Image.open(cpu/'RGB_reference.tif').convert('RGB'),dtype=np.float32);assert a.shape==(500,500,3)
    gray=a.mean(axis=2,keepdims=True);roof=np.clip((.3*a+.7*gray)*.42+np.array([186,194,204])*.58,0,255).astype('uint8')
    f=io.BytesIO();Image.fromarray(roof).save(f,format='PNG');return [f.getvalue()]+maps
class Writer:
    def __init__(self,maps):
        self.b=bytearray();self.d={'asset':{'version':'2.0','generator':'CC6 D HLOD R01'},'scene':0,'scenes':[{'nodes':[]}],'nodes':[],'meshes':[],'accessors':[],'bufferViews':[],'images':[],'textures':[],'samplers':[{'magFilter':9729,'minFilter':9987,'wrapS':33071,'wrapT':33071},{'magFilter':9729,'minFilter':9987,'wrapS':10497,'wrapT':10497}],'materials':[]}
        for i,b in enumerate(maps):
            self.d['images'].append({'bufferView':self.view(b),'mimeType':'image/png'})
            self.d['textures'].append({'source':i,'sampler':0 if i==0 else 1})
        for i,n in enumerate(('roof','wall0','wall1','neutral')):
            p={'metallicFactor':0,'roughnessFactor':.88}
            m={'name':n,'pbrMetallicRoughness':p}
            if i<3:p['baseColorTexture']={'index':[0,1,3][i]}
            else:p['baseColorFactor']=[.24,.24,.24,1]
            if i in (1,2):m.update(emissiveTexture={'index':[2,4][i-1]},emissiveFactor=[1,1,1])
            self.d['materials'].append(m)
    def view(self,b,target=None):
        self.b.extend(b'\0'*((-len(self.b))%4));v={'buffer':0,'byteOffset':len(self.b),'byteLength':len(b)}
        if target:v['target']=target
        self.b.extend(b);i=len(self.d['bufferViews']);self.d['bufferViews'].append(v);return i
    def ac(self,a,index=False):
        a=np.ascontiguousarray(a,dtype='<u4' if index else '<f4');n=len(a);a=a.reshape(n,-1)
        assert np.isfinite(a).all() and n
        i=len(self.d['accessors']);self.d['accessors'].append({'bufferView':self.view(a.tobytes(),34963 if index else 34962),'componentType':5125 if index else 5126,'count':n,'type':{1:'SCALAR',2:'VEC2',3:'VEC3'}[a.shape[1]],'min':a.min(0).tolist(),'max':a.max(0).tolist()});return i
    def add(self,name,groups,offset,indexed,extras):
        ps=[]
        for mat,arrays in sorted(groups.items()):
            v=np.concatenate(arrays,axis=0).astype('<f4');assert len(v)%3==0
            idx=None
            if indexed:
                v,idx=np.unique(v,axis=0,return_inverse=True)
            p={'attributes':{'POSITION':self.ac(v[:,:3]),'NORMAL':self.ac(v[:,3:6]),'TEXCOORD_0':self.ac(v[:,6:])},'mode':4,'material':mat}
            if idx is not None:p['indices']=self.ac(idx.reshape(-1,1),True)
            ps.append(p)
        k=len(self.d['meshes']);self.d['meshes'].append({'name':name,'primitives':ps})
        self.d['nodes'].append({'name':name,'mesh':k,'translation':offset.tolist(),'extras':extras});self.d['scenes'][0]['nodes'].append(k)
    def write(self,path):
        self.d['buffers']=[{'byteLength':len(self.b)}];j=json.dumps(self.d,separators=(',',':'),allow_nan=False).encode();j+=b' '*((-len(j))%4);self.b.extend(b'\0'*((-len(self.b))%4))
        with path.open('xb') as f:f.write(struct.pack('<4sII',b'glTF',2,28+len(j)+len(self.b))+struct.pack('<I4s',len(j),b'JSON')+j+struct.pack('<I4s',len(self.b),b'BIN\0')+self.b)
def main():
    p=argparse.ArgumentParser();p.add_argument('cpu',type=Path);p.add_argument('c_material_archive',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    r=json.loads((a.cpu/'report.json').read_text());assert r['bbox_rd']==[114250,484250,114750,484750]
    for n,m in r['outputs'].items():assert sha((a.cpu/n).read_bytes())==m['sha256']
    d,b=load(a.cpu/'C_fixture_buildings.glb');maps=image_maps(a.cpu,a.c_material_archive)
    a.out.mkdir(exist_ok=False,parents=True);w1,w2=Writer(maps),Writer(maps);allgroups={};rows=[];bbox=r['bbox_rd'];origin=r['origin_rd'];offset=np.array([(bbox[0]+bbox[2])/2-origin[0],0,origin[1]-(bbox[1]+bbox[3])/2])
    for n in d['nodes']:
        k=n['name'];h=n['extras']['height']['base_y'];family=int(sha(k.encode())[:8],16)%2;groups={}
        for pr in d['meshes'][n['mesh']]['primitives']:
            pos=arr(d,b,pr['attributes']['POSITION']).astype(np.float64)+n['translation'];norm=arr(d,b,pr['attributes']['NORMAL']);assert len(pos)%3==0
            for xyz,nrm in zip(pos.reshape(-1,3,3),norm.reshape(-1,3,3)):
                x,y,z=xyz.T;nx,ny,nz=nrm[0];rdx=x+origin[0];rdy=origin[1]-z
                cut=any(np.all(np.abs(c-edge)<.001) for c,edge in ((rdx,bbox[0]),(rdx,bbox[2]),(rdy,bbox[1]),(rdy,bbox[3])))
                if ny>.5:mat=0;uv=np.stack(((rdx-bbox[0])/500,(bbox[3]-rdy)/500),1)
                elif ny<-.5 or cut:mat=3;uv=np.zeros((3,2))
                else:mat=1+family;uv=np.stack(((x*nz-z*nx)/12,1-(y-h)/11.6),1)
                v=np.column_stack((xyz-offset,nrm,uv)).astype('<f4');groups.setdefault(mat,[]).append(v)
        w1.add(k,groups,offset,False,{'bgt_id':k})
        for m,g in groups.items():allgroups.setdefault(m,[]).extend(g)
        rows.append({'bgt_id':k,'triangles_by_material':{str(m):len(g) for m,g in groups.items()}})
    w2.add('D_114250_484250',allgroups,offset,True,{'building_count':len(rows),'bbox_rd':bbox})
    w1.write(a.out/'D_individual.glb');w2.write(a.out/'D_hlod.glb')
    (a.out/'ownership.json').write_text(json.dumps({'bbox_rd':bbox,'origin_rd':origin,'source_cpu_sha256':r['outputs']['C_fixture_buildings.glb']['sha256'],'buildings':rows,'skipped':r['skipped'],'textures_sha256':[sha(x) for x in maps]},indent=2)+'\n')
if __name__=='__main__':main()
