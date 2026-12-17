"""CC6 F isolated regional background prototype, not a production tile or accepted scene.
Reuse CC3 80 km atlas and 24 km coarse height source. Explicit RH RD conversion.
"""
import argparse, json, math, zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from build_d_hlod_r09f import Writer,sha,load,arr
PINS={'height.json':'c5b2afc04c8b3fb0a14d232b9d111cb6d40d0edbbaf9df6b361b5749915c289c','regional-albedo.jpg':'c92e31c2a748f85ca4fc0d67bd3aacf718dd54365a378ef67ca2aa1e9172d310','aerial-lightfield.png':'23ef8c3dbd1a8c23463efadef952ff4dbc0c66bb9967a7843d3a1c9eb079f3de'}
ORIGIN=np.array([116736.927,484336.787]); INNER=6000; OUTER=39000
def smooth(t):
    t=np.clip(t,0,1);return t*t*(3-2*t)
def sampled(d,x,z):
    # Source raster column index increases east, row increases south; current RD origin differs from old.
    a=np.asarray(d['values']).reshape(481,481);e=x+ORIGIN[0];n=ORIGIN[1]-z
    u=np.clip((.5+(e-d['centerRD'][0])/24000)*481-.5,0,480);v=np.clip((.5+(d['centerRD'][1]-n)/24000)*481-.5,0,480)
    i=np.floor(u).astype(int);j=np.floor(v).astype(int);k=np.minimum(i+1,480);l=np.minimum(j+1,480)
    s=u-i;t=v-j
    return (a[j,i]*(1-s)+a[j,k]*s)*(1-t)+(a[l,i]*(1-s)+a[l,k]*s)*t
def coords():
    a=list(range(-OUTER,-12000,1000))+list(range(-12000,12001,250))+list(range(13000,OUTER+1,1000))
    return np.array(a,float)
def build(source,out):
    dct={n:(source/n).read_bytes() for n in PINS}
    assert all(sha(b)==PINS[n] for n,b in dct.items())
    d=json.loads(dct['height.json']);assert d['centerRD']==[116702,484399] and d['extent']==24000 and len(d['values'])==481**2 and np.isfinite(d['values']).all()
    for n in ('regional-albedo.jpg','aerial-lightfield.png'):
        with Image.open(source/n) as im:assert im.size==(4096,4096);im.load()
    axes=coords();x,z=np.meshgrid(axes,axes);r=np.maximum(abs(x),abs(z));oldx=ORIGIN[0]+x-d['centerRD'][0];oldz=d['centerRD'][1]-(ORIGIN[1]-z)
    # Only F. Preserve flat core contract at inner boundary; tapered curvature on the far region.
    # No claimed measured terrain beyond the legacy height grid.
    h=sampled(d,x,z)*(1-smooth((np.maximum(abs(oldx),abs(oldz))-12000)/4000))
    curve=(x*x+z*z)/12742000*smooth((r-INNER)/6000)
    y=h-curve;pos=np.stack((x,y,z),-1).reshape(-1,3)
    # Legacy texture faces west-positive X; glTF UV v increases down. No independent absolute texture registration claim.
    uv=np.stack((.5-oldx/80000,.5+oldz/80000),-1).reshape(-1,2)
    assert np.all((uv>=0)&(uv<=1))
    w=len(axes);idx=[]
    for j in range(w-1):
        for i in range(w-1):
            if max(abs((axes[i]+axes[i+1])/2),abs((axes[j]+axes[j+1])/2))<INNER:continue
            a=j*w+i;b=a+1;c=a+w;e=c+1;idx.extend((a,c,b,b,c,e))
    idx=np.array(idx,dtype=np.uint32).reshape(-1,3)
    normal=np.zeros_like(pos);cross=np.cross(pos[idx[:,1]]-pos[idx[:,0]],pos[idx[:,2]]-pos[idx[:,0]])
    assert np.all(cross[:,1]>0)
    for k in range(3):np.add.at(normal,idx[:,k],cross)
    used=np.unique(idx);remap=np.full(len(pos),-1,dtype=int);remap[used]=np.arange(len(used));idx=remap[idx]
    pos=pos[used];uv=uv[used];normal=normal[used];normal/=np.linalg.norm(normal,axis=1)[:,None]
    w=Writer([]);w.d['asset']['generator']='CC6 F regional R01 isolated';w.d['materials']=[{'name':'F snow and night atlas provisional','pbrMetallicRoughness':{'baseColorTexture':{'index':0},'metallicFactor':0,'roughnessFactor':1},'emissiveTexture':{'index':1},'emissiveFactor':[1,1,1]}]
    for i,(n,mt) in enumerate([('regional-albedo.jpg','image/jpeg'),('aerial-lightfield.png','image/png')]):
        w.d['images'].append({'bufferView':w.view(dct[n]),'mimeType':mt});w.d['textures'].append({'source':i,'sampler':0})
    p={'attributes':{'POSITION':w.ac(pos),'NORMAL':w.ac(normal),'TEXCOORD_0':w.ac(uv)},'indices':w.ac(idx.reshape(-1,1),True),'material':0,'mode':4}
    w.d['meshes']=[{'name':'F regional ring','primitives':[p]}];w.d['nodes']=[{'mesh':0,'name':'F regional ring'}];w.d['scenes'][0]['nodes']=[0]
    out.mkdir(parents=True,exist_ok=False);path=out/'F_regional.glb';w.write(path)
    # Independent serialized readback: exact planar area and no cells inside E, valid winding/UV, texture bytes.
    g,b=load(path);q=g['meshes'][0]['primitives'][0];v=arr(g,b,q['attributes']['POSITION']);u=arr(g,b,q['attributes']['TEXCOORD_0']);ix=arr(g,b,q['indices']).reshape(-1,3);tris=v[ix].astype(float)
    area=np.cross(tris[:,1]-tris[:,0],tris[:,2]-tris[:,0])[:,1]/2
    assert (area>0).all() and abs(area.sum()-(4*OUTER**2-4*INNER**2))<1e-4
    lo=tris[:,:,[0,2]].min(axis=1);hi=tris[:,:,[0,2]].max(axis=1)
    assert np.all((lo[:,0]>=INNER)|(hi[:,0]<=-INNER)|(lo[:,1]>=INNER)|(hi[:,1]<=-INNER))
    assert np.all((u>=0)&(u<=1))
    for image,n in zip(g['images'],('regional-albedo.jpg','aerial-lightfield.png')):
        view=g['bufferViews'][image['bufferView']];o=view['byteOffset'];assert sha(b[o:o+view['byteLength']])==PINS[n]
    # field-of-view sensitivity, not a route approval. Fog EXP2 is current test value.
    vis=[]
    for altitude in [5000,3500,1500,450]:
        for depression in [90,65,45,25,10]:
            half=25
            distance=None if depression<=half else altitude/math.tan(math.radians(depression-half))
            vis.append({'height_m':altitude,'depression_deg':depression,'far_center_ray_m':distance,'crosses_F_center_ray':distance is None or distance>INNER})
    report={'revision':'R09F_F_REGIONAL_R01','status':'PASS_CPU_FIXTURE_ONLY','source_sha256':PINS,'origin_rd':ORIGIN.tolist(),'inner_m':INNER,'outer_m':OUTER,'vertices':len(v),'triangles':len(ix),'area_m2':float(area.sum()),'bytes':path.stat().st_size,'sha256':sha(path.read_bytes()),'fog_visibility':{str(k):math.exp(-(.000105*k*1000)**2) for k in [6,12,20,30,39]},'camera_sensitivity':vis,'limitations':['legacy atlas approximate, not independently georegistered','legacy height locally crosschecked separately, filled values and vertical accuracy unresolved','curvature and distant height approximation candidate','no terrain inside E, no seam acceptance','native/visual NOT_RUN, actual route and atmosphere not set']}
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:report[k] for k in ('status','vertices','triangles','bytes','sha256','fog_visibility')},indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('out',type=Path);a=p.parse_args();build(a.source,a.out)
