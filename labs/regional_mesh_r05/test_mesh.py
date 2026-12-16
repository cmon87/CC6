"""CPU tests: independent rasterio/GDAL adapter, actual R04 sample, 49-tile fixture, no rendering."""
from pathlib import Path
import math,json,struct,hashlib,tempfile,io,os,gzip,glob,re
import numpy as np,rasterio,trimesh
from rasterio.enums import Resampling
from PIL import Image
ROOT=Path(__file__).parent
REG_ROOT=ROOT;REG_ORIGIN=[116736.927,484336.787]
def need(ok,msg):
    if not ok:raise ValueError(msg)
exec(compile((ROOT/'mesh.py').read_text(),'mesh.py','exec'))
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def decode(p):
    b=p.read_bytes();magic,version,size=struct.unpack_from('<4sII',b);assert (magic,version,size)==(b'glTF',2,len(b));n,tag=struct.unpack_from('<I4s',b,12);assert tag==b'JSON';d=json.loads(b[20:20+n]);off=20+n+8;raw=b[off:];assert len(raw)==d['buffers'][0]['byteLength'];return d,raw

def verify(p,r):
    d,b=decode(p);assert len(d['nodes'])==len(d['meshes'])==len(d['images']);faces=0;shared={}
    def data(i):
        a=d['accessors'][i];v=d['bufferViews'][a['bufferView']];return np.frombuffer(b,dtype='<f4' if a['componentType']==5126 else '<u2',count=a['count']*{'VEC3':3,'VEC2':2,'SCALAR':1}[a['type']],offset=v['byteOffset'])
    for i,m in enumerate(d['meshes']):
        a=m['primitives'][0];v=data(a['attributes']['POSITION']).reshape(-1,3);uv=data(a['attributes']['TEXCOORD_0']).reshape(-1,2);f=data(a['indices']).reshape(-1,3);assert np.isfinite(v).all() and f.max()<len(v) and uv.min()>=0 and uv.max()<=1
        norm=np.cross(v[f[:,1]]-v[f[:,0]],v[f[:,2]]-v[f[:,0]]);assert (norm[:,1]>0).all();faces+=len(f)
        for x,y,z in v:
            k=(float(x),float(z));assert k not in shared or shared[k]==y;shared[k]=y
        im=d['images'][i];view=d['bufferViews'][im['bufferView']];Image.open(io.BytesIO(b[view['byteOffset']:view['byteOffset']+view['byteLength']])).verify()
    assert faces==r['triangles']==2*r['supported_cells']
    sc=trimesh.load(p,force='scene',process=False);assert sum(len(g.faces) for g in sc.geometry.values())==faces
    return {'triangles':faces,'nodes':len(d['nodes']),'shared_positions':len(shared),'trimesh':'PASS','jpeg':'PASS','winding':'PASS','shared_vertices':'PASS'}

with tempfile.TemporaryDirectory() as t:
    tmp=Path(t);report= json.load(gzip.open(glob.glob('/mnt/data/cc6_region_check/*')[0]));sample=Path('/mnt/data/cc6_region_sample');tile='116000_484000'
    for k in ('DTM','RGB'):assert digest(sample/(k+'.tif.tiff'))==MESH_EXPECTED[tile][k]
    def actual(x,y):
        with rasterio.open(sample/'DTM.tif.tiff') as d:a=d.read(1,out_shape=(50,50),resampling=Resampling.average)
        with rasterio.open(sample/'RGB.tif.tiff') as d:b=d.read(out_shape=(3,500,500),resampling=Resampling.average).transpose(1,2,0)
        f=io.BytesIO();Image.fromarray(b).save(f,format='JPEG',quality=90);return a.ravel().tolist(),f.getvalue()
    p=tmp/'sample.glb';r=mesh_build([(116000,484000)],actual,p);v=verify(p,r);assert r['supported_cells']==2399 and r['missing_cells']==101;print('PASS real source',v,r['missing_cells'])
    sample_result={**r,'decode':v,'source_hashes':'2/2 PASS','adapter':'rasterio 1.5.0 GDAL area average and PIL JPEG; native CLI NOT_RUN'}
    # Full coverage fixture with a seam and a deliberately absent area. No fill, including tile boundary.
    f=io.BytesIO();Image.new('RGB',(500,500),(65,95,70)).save(f,format='JPEG',quality=90);jpg=f.getvalue()
    tiles=[(x,y) for x in range(113000,120000,1000) for y in range(481000,488000,1000)]
    def synth(x,y):return [float('nan') if x==116000 and y==484000 and 10<=i%50<20 and 10<=i//50<20 else (x-113000)/10000+(y-481000)/10000+i/10000 for i in range(2500)],jpg
    p=tmp/'all.glb';r=mesh_build(tiles,synth,p);v=verify(p,r);assert r['bbox_rd']==[113000,481000,120000,488000] and r['missing_cells']==100 and r['triangles']==244800;print('PASS 49 tile fixture',v)
    fixture_result={**r,'decode':v,'bytes':p.stat().st_size}
    try:mesh_build([tiles[0],tiles[-1]],synth,tmp/'bad.glb');raise AssertionError('missing rectangle accepted')
    except ValueError:pass
    try:mesh_build([tiles[0]],lambda x,y:([float('inf')]*2500,jpg),tmp/'bad2.glb');raise AssertionError('invalid height accepted')
    except ValueError:pass
    print('PASS invalid coverage and height rejected')
    (ROOT/'test_report.json').write_text(json.dumps({'status':'PASS_CPU_ONLY','checks':'4/4 PASS','source_sample':sample_result,'synthetic_49_tile':fixture_result,'native':'NOT_RUN'},indent=2)+'\n')
