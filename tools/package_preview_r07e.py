#!/usr/bin/env python3
"""Package the accepted R07A/B geographic candidate and unchanged R02 texture. No render."""
import argparse, hashlib, io, json, pathlib as P, struct, zipfile, platform
import numpy as np
from PIL import Image
import trimesh
EXPECTED={'r02':'b57d0c0bdc398544a7eb08b326b88e7388f308e2d7a131cccafe46d33cdd71d7','r07a':'0a4aab43f88efe4e74238e178137d430c7e1c0a7f82adcbffae9a07003ee96df','r07b':'451c13ae8ae5032f2f48735a6acdf606f722f5944cb156daa67e65de6572502b'}
REF='6e3bf39074d516ceee617eb5bbe56fc3ce7a73fa'
def sha(b):return hashlib.sha256(b).hexdigest()
def need(ok,msg):
    if not ok:raise ValueError(msg)
def glb(raw):
    need(struct.unpack_from('<4sII',raw)==(b'glTF',2,len(raw)),'GLB header');n,t=struct.unpack_from('<I4s',raw,12);need(t==b'JSON','JSON chunk');j=json.loads(raw[20:20+n]);size,t=struct.unpack_from('<I4s',raw,20+n);need(t==b'BIN\0' and size==len(raw)-28-n,'BIN chunk');return j,raw[28+n:]
def view(j,b,i):
    v=j['bufferViews'][i];o=v.get('byteOffset',0);return b[o:o+v['byteLength']]
def acc(j,b,i):
    a=j['accessors'][i];d={5126:'<f4',5125:'<u4'}[a['componentType']];n={'SCALAR':1,'VEC2':2,'VEC3':3}[a['type']];v=j['bufferViews'][a['bufferView']];need('byteStride' not in v and 'sparse' not in a,'unexpected accessor encoding');o=a.get('byteOffset',0);return np.frombuffer(view(j,b,a['bufferView']),dtype=d,count=a['count']*n,offset=o).reshape(a['count'],n)
def write(j,b):
    b=bytes(b);b+=b'\0'*((-len(b))%4);j['buffers'][0]['byteLength']=len(b);raw=json.dumps(j,separators=(',',':'),allow_nan=False).encode();raw+=b' '*((-len(raw))%4);return struct.pack('<4sII',b'glTF',2,28+len(raw)+len(b))+struct.pack('<I4s',len(raw),b'JSON')+raw+struct.pack('<I4s',len(b),b'BIN\0')+b
def extract(path,expected):
    need(sha(path.read_bytes())==expected,'archive hash '+str(path));z=zipfile.ZipFile(path);need(z.testzip() is None,'ZIP CRC');return z
def main():
    p=argparse.ArgumentParser();[p.add_argument('--'+k,type=P.Path,required=True) for k in EXPECTED];p.add_argument('--out',type=P.Path,required=True);a=p.parse_args();a.out.mkdir(exist_ok=False,parents=True)
    with extract(a.r02,EXPECTED['r02']) as old,extract(a.r07a,EXPECTED['r07a']) as za,extract(a.r07b,EXPECTED['r07b']) as zb:
        report_a=json.loads(za.read('report.json'));report_b=json.loads(zb.read('report.json'));report_old=json.loads(old.read('report.json'));oldraw=old.read('RADION_terrain_preview.glb');landraw=zb.read('land_shore_candidate.glb');build=za.read('building_envelopes.glb')
        need(sha(oldraw)==report_old['outputs']['RADION_terrain_preview.glb']['sha256'] and sha(landraw)==report_b['outputs']['land_shore_candidate.glb']['sha256'] and sha(build)==report_a['outputs']['building_envelopes.glb']['sha256'],'source assets')
        j0,b0=glb(oldraw);j,b=glb(landraw);jb,bb=glb(build);origin=np.array(report_a['rd_origin']);bbox=np.array(report_a['bbox_rd']);need(j0['extras']['rd_origin']==origin.tolist() and j0['extras']['bbox_rd']==bbox.tolist(),'origin and texture bounds')
        def uv(pos):return np.column_stack([(pos[:,0].astype('f8')+origin[0]-bbox[0])/(bbox[2]-bbox[0]),(pos[:,2].astype('f8')+bbox[3]-origin[1])/(bbox[3]-bbox[1])]).astype('<f4')
        p0=j0['meshes'][0]['primitives'][0];oldpos=acc(j0,b0,p0['attributes']['POSITION']);olduv=acc(j0,b0,p0['attributes']['TEXCOORD_0']);need(np.max(np.abs(uv(oldpos)-olduv))<2e-7,'old texture orientation')
        image=view(j0,b0,j0['images'][0]['bufferView']);im=Image.open(io.BytesIO(image));im.load();need(im.size==(2000,2000) and im.format=='JPEG','source image')
        prim=j['meshes'][0]['primitives'][0];pos=acc(j,b,prim['attributes']['POSITION']);faces=acc(j,b,prim['indices']).reshape(-1,3);u=uv(pos);need(len(pos)==67783 and len(faces)==126049 and np.isfinite(u).all() and u.min()>=-2e-7 and u.max()<=1+2e-7,'land mesh/UV bounds');u=np.clip(u,0,1)
        # Preserve every existing position/index byte. Only add the proven source texture and UVs.
        buf=bytearray(b)
        def add(data,target=None):
            buf.extend(b'\0'*((-len(buf))%4));v={'buffer':0,'byteOffset':len(buf),'byteLength':len(data)}
            if target:v['target']=target
            j['bufferViews'].append(v);buf.extend(data);return len(j['bufferViews'])-1
        v=add(u.tobytes(),34962);j['accessors'].append({'bufferView':v,'componentType':5126,'count':len(u),'type':'VEC2'});prim['attributes']['TEXCOORD_0']=len(j['accessors'])-1;prim['material']=0
        j['images']=[{'bufferView':add(image),'mimeType':'image/jpeg'}];j['samplers']=[{'wrapS':33071,'wrapT':33071,'magFilter':9729,'minFilter':9987}];j['textures']=[{'source':0,'sampler':0}];j['extensionsUsed']=['KHR_materials_unlit'];j['materials']=[{'name':'PDOK aerial diagnostic','pbrMetallicRoughness':{'baseColorTexture':{'index':0},'metallicFactor':0,'roughnessFactor':1},'extensions':{'KHR_materials_unlit':{}}}];j['extras']={'rd_origin':origin.tolist(),'bbox_rd':bbox.tolist(),'axes':'RH X east Y up Z south','water':'excluded, elevation unresolved','texture':'R02 original JPEG, 0.25 m/pixel','vertical_datum':'candidate, absolute provenance unresolved'}
        new=write(j,buf);jr,br=glb(new);pr=jr['meshes'][0]['primitives'][0];need(np.array_equal(acc(jr,br,pr['attributes']['POSITION']),pos) and np.array_equal(acc(jr,br,pr['indices']).reshape(-1,3),faces),'geometry preserved');uu=acc(jr,br,pr['attributes']['TEXCOORD_0']);need(np.array_equal(uu,u) and view(jr,br,jr['images'][0]['bufferView'])==image,'texture/UV readback');need(np.all(np.cross(pos[faces[:,1]]-pos[faces[:,0]],pos[faces[:,2]]-pos[faces[:,0]])[:,1]>0),'winding');bc=sum(jb['accessors'][p['indices']]['count']//3 for m in jb['meshes'] for p in m['primitives']);need(len(jb['meshes'])==175 and bc==5776,'buildings count')
        files={'radion_land_r07e.glb':new,'radion_buildings_r07e.glb':build};
        for name,raw in files.items():(a.out/name).write_bytes(raw)
        # Independent library readback, not a render.
        land=trimesh.load(a.out/'radion_land_r07e.glb',force='mesh',process=False);buildings=trimesh.load(a.out/'radion_buildings_r07e.glb',force='scene');need(len(land.faces)==126049 and len(buildings.geometry)==175 and sum(len(g.faces) for g in buildings.geometry.values())==5776,'independent load counts');need(all(g.is_watertight for g in buildings.geometry.values()),'buildings topology')
        r={'schema':1,'base_ref':REF,'script_sha256':sha(P.Path(__file__).read_bytes()),'environment':{'python':platform.python_version(),'numpy':np.__version__,'trimesh':trimesh.__version__},'inputs':EXPECTED,'bbox_rd':bbox.tolist(),'rd_origin':origin.tolist(),'texture':{'source_glb_sha256':sha(oldraw),'jpeg_sha256':sha(image),'size_px':list(im.size),'pixel_m':.25,'orientation_error_vs_r02':float(np.max(np.abs(uv(oldpos)-olduv))),'embedded_image_identical':True},'land':{'vertices':len(pos),'faces':len(faces),'position_and_indices_identical':True,'uv_readback':'PASS'},'buildings':{'objects':175,'faces':bc,'original_glb_identical':True,'deferred':19,'height_status':'INCONCLUSIVE'},'water_height':'INCONCLUSIVE; water excluded, no plane','vertical_datum':'INCONCLUSIVE','validation':'PASS CPU packaging and independent GLB readback','native':'NOT_RUN','visual':'NOT_RUN','files':{n:{'sha256':sha(b),'bytes':len(b)} for n,b in files.items()}}
        (a.out/'report.json').write_text(json.dumps(r,indent=2,allow_nan=False)+'\n');print(json.dumps(r,indent=2))
if __name__=='__main__':main()
