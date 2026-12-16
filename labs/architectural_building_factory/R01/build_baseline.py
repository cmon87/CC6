"""CC6 ABF R01: explicit geometric comparison candidate, not AI mesh reconstruction.
All coordinates are metres, glTF Y up, front faces negative Z. No renderer used.
"""
import argparse, json, struct, hashlib
from pathlib import Path
import trimesh
import numpy as np
from trimesh.visual.material import PBRMaterial
from trimesh.visual.texture import TextureVisuals

def build(width=16., depth=22., height=6.4):
    if width<14 or depth<12 or height<6.2: raise ValueError('outside validated design range')
    s=trimesh.Scene(); specs={
      'wall_brick':([.34,.16,.10,1],.86,0),'wall_steel':([.28,.37,.43,1],.5,.65),
      'frame':([.11,.12,.13,1],.42,.55),'sill':([.52,.51,.47,1],.8,0),
      'roof_bitumen':([.16,.16,.16,1],.95,0),'door_steel':([.12,.13,.14,1],.54,.55),
      'interior':([.65,.62,.56,1],.9,0),'glass':([.62,.75,.80,.20],.14,0),
      'emission':([.9,.75,.5,1],.65,0)}
    mats={k:PBRMaterial(name=k,baseColorFactor=c,roughnessFactor=r,metallicFactor=m,alphaMode='BLEND' if k=='glass' else 'OPAQUE',emissiveFactor=[0.,0.,0.] if k=='emission' else None) for k,(c,r,m) in specs.items()}
    def box(name,mat,x0,x1,y0,y1,z0,z1):
        if min(x1-x0,y1-y0,z1-z0)<=1e-7: raise ValueError((name,'invalid extent'))
        mesh=trimesh.creation.box(extents=[x1-x0,y1-y0,z1-z0]);mesh.apply_translation([(x0+x1)/2,(y0+y1)/2,(z0+z1)/2]);mesh.visual=TextureVisuals(material=mats[mat]);s.add_geometry(mesh,node_name=name,geom_name=name)
    t=.22; split=7.1; openings=[('w0',.7,4.4,.95,2.38),('entry',5.05,6.6,.18,2.5),('w1',.7,3.55,3.75,5.25),('w2',4.35,6.55,3.75,5.25),('loading',split+1.6,split+6.05,.18,4.5)]
    # Partition facade around true openings. No opaque wall behind glazing.
    xs=sorted(set([0.,split,width]+[a for _,a,b,c,d in openings]+[b for _,a,b,c,d in openings])); ys=sorted(set([0.,2.8,5.65,height]+[c for _,a,b,c,d in openings]+[d for _,a,b,c,d in openings])); blocked=0; wall_cells=0
    for i,(a,b) in enumerate(zip(xs,xs[1:])):
      for j,(c,d) in enumerate(zip(ys,ys[1:])):
        x,y=(a+b)/2,(c+d)/2
        if any(l<x<r and lo<y<hi for _,l,r,lo,hi in openings): blocked+=1; continue
        mat='wall_brick' if (x<split and y<5.65) or y<2.8 else 'wall_steel'
        box(f'front_{i}_{j}',mat,a,b,c,d,0,t);wall_cells+=1
    for name,l,r,lo,hi in openings:
      f=.065
      for k,a,b,c,d in [('left',l,l+f,lo,hi),('right',r-f,r,lo,hi),('bottom',l+f,r-f,lo,lo+f),('top',l+f,r-f,hi-f,hi)]:box(name+'_'+k,'frame',a,b,c,d,.02,.16)
      if name=='loading':
        band=lo+1.85; box(name+'_lower','door_steel',l+f,r-f,lo+f,band,.15,.22);box(name+'_upper','door_steel',l+f,r-f,band+.42,hi-f,.15,.22)
        box(name+'_glass','glass',l+f,r-f,band,band+.42,.16,.19)
      else:
        box(name+'_glass','glass',l+f,r-f,lo+f,hi-f,.12,.15)
        if name.startswith('w'):
          n=3 if name=='w0' else 2
          for i in range(1,n):
            x=l+(r-l)*i/n;box(f'{name}_mullion_{i}','frame',x-f/2,x+f/2,lo+f,hi-f,.035,.16)
          box(name+'_sill','sill',l-.06,r+.06,lo-.06,lo,-.1,.19)
    for side,x0,x1,z0,z1 in [('left',0,t,t,depth-t),('right',width-t,width,t,depth-t),('back',0,width,depth-t,depth)]:
      box(side+'_brick','wall_brick',x0,x1,0,2.8,z0,z1);box(side+'_steel','wall_steel',x0,x1,2.8,height,z0,z1)
    box('floor','interior',t,width-t,0,.18,t,depth-t)
    box('office_upper_floor','interior',t,split,3.05,3.22,t,7.8)
    box('office_partition','interior',split,split+.13,.18,height-.25,t,7.8)
    box('office_back_wall','interior',t,split,0,height-.25,7.8,7.95)
    box('roof','roof_bitumen',0,width,height-.24,height,0,depth)
    for name,x0,x1,z0,z1 in [('front',0,width,0,.16),('rear',0,width,depth-.16,depth),('left',0,.16,.16,depth-.16),('right',width-.16,width,.16,depth-.16)]:box('parapet_'+name,'sill',x0,x1,height,height+.18,z0,z1)
    for name,x,z in [('a',3,6),('b',12,13)]:box('vent_'+name,'wall_steel',x,x+.4,height,height+.45,z,z+.4)
    box('roof_hvac','wall_steel',7,8.1,height,height+.65,10,11.1)
    for i,y in enumerate([2.85,5.95]):box('office_light_'+str(i),'emission',2.2,3.4,y,y+.06,2.2,2.45)
    return s,{'wall_cells':wall_cells,'opening_cells':blocked,'opening_count':len(openings),'dimensions_m':[width,depth,height]}

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=Path(__file__).parent);p.add_argument('--width',type=float,default=16);p.add_argument('--depth',type=float,default=22);p.add_argument('--height',type=float,default=6.4);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 s,info=build(a.width,a.depth,a.height);out=a.out/'ABF_07_01_GEOMETRY_CONTROL_R01.glb';report=a.out/'geometry_control_test.json';out.write_bytes(s.export(file_type='glb'));data=out.read_bytes();magic,version,total=struct.unpack_from('<4sII',data);n,typ=struct.unpack_from('<II',data,12);doc=json.loads(data[20:20+n]);re=trimesh.load(out,force='scene');materials={m['name']:m for m in doc['materials']};checks={'glb_header':magic==b'glTF' and version==2 and total==len(data),'geometry_count':len(re.geometry)==len(s.geometry),'finite_bounds':bool(np.isfinite(re.bounds).all()),'positive_closed_boxes':all(g.is_watertight and g.volume>0 for g in re.geometry.values()),'separate_materials':set(materials)=={'wall_brick','wall_steel','frame','sill','roof_bitumen','door_steel','interior','glass','emission'},'glass_blend':materials['glass'].get('alphaMode')=='BLEND','day_emission_off':all(v==0 for v in materials['emission'].get('emissiveFactor',[0,0,0])),'real_openings_layout':info['opening_cells']>0 and info['opening_count']==5,'bounds_dimensions':bool(np.allclose(re.extents,[a.width,a.height+.65,a.depth+.1],atol=.001))};
 evidence={'scope':'manual parametric geometric control derived from image design; NOT AI image-to-3D, no phototextures, unseen sides provisional','trimesh':trimesh.__version__,'numpy':np.__version__,'model_sha256':sha(out),'script_sha256':sha(Path(__file__)),'checks':checks,'info':info,'mesh_count':len(re.geometry),'triangles':sum(len(g.faces) for g in re.geometry.values()),'bounds':re.bounds.tolist(),'native':'NOT_RUN','visual':'NOT_RUN','lod':'NOT_RUN','facade_integration':'NOT_RUN'};report.write_text(json.dumps(evidence,indent=2));print(json.dumps(evidence,indent=2));assert all(checks.values())
if __name__=='__main__':main()
