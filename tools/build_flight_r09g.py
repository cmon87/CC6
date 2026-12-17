"""Offline R09G assembled flight additions. Run from source root with NumPy/Pillow.
BGT geometry generalized, provisional heights; no new source acquisition."""
import argparse, collections, gzip, hashlib, io, json, math, zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from build_d_hlod_r09f import Writer,sha,load,arr
from build_f_background_r09f import ORIGIN,sampled
CORE=[116200,483800,117400,485000]
FIXTURES=[[115500,484250,115750,484500],[114250,484250,114750,484750],[113000,484250,113200,484750]]
REAL=[113000,481000,120000,488000]
PIN='4fdc9bade1d02b5aa33fce828301e9957d2316fa4c57802f9c3764f799eab2c4'
def cross(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
def hull(seq):
    pts=sorted(set(tuple(p[:2]) for p in seq));lo=[];hi=[]
    for line,buf in ((pts,lo),(pts[::-1],hi)):
        for p in line:
            while len(buf)>=2 and cross(buf[-2],buf[-1],p)<=0:buf.pop()
            buf.append(p)
    ring=lo[:-1]+hi[:-1]
    while len(ring)>12:
        k=min(range(len(ring)),key=lambda i:abs(cross(ring[i-1],ring[i],ring[(i+1)%len(ring)])))
        ring.pop(k)
    return ring
def intersects(bounds,box):return bounds[0]<box[2] and bounds[2]>box[0] and bounds[1]<box[3] and bounds[3]>box[1]
def in_box(bounds,box):return bounds[0]>=box[0] and bounds[1]>=box[1] and bounds[2]<=box[2] and bounds[3]<=box[3]
def mesh(w,name,p,n,uv,ix,mat=0,extras=None):
    k=len(w.d['meshes']);w.d['meshes'].append({'name':name,'primitives':[dict(attributes=dict(POSITION=w.ac(p),NORMAL=w.ac(n),TEXCOORD_0=w.ac(uv)),indices=w.ac(np.asarray(ix).reshape(-1,1),True),mode=4,material=mat)]})
    w.d['nodes'].append(dict(name=name,mesh=k,extras=extras or {}));w.d['scenes'][0]['nodes'].append(k)
def terrain(src,fsrc,out):
    d,b=load(src/'world.glb');q=d['meshes'][0]['primitives'][0];v=arr(d,b,q['attributes']['POSITION'])
    xs=np.unique(v[v[:,2]==v[:,2].min(),0]);zs=np.unique(v[v[:,0]==v[:,0].min(),2]);assert len(xs)==351 and len(zs)==351
    i=np.rint((v[:,0]-xs[0])/20).astype(int);j=np.rint((v[:,2]-zs[0])/20).astype(int);sel=(np.abs(v[:,0]-xs[i])<.001)&(np.abs(v[:,2]-zs[j])<.001)
    grid=np.full((351,351),np.nan);grid[j[sel],i[sel]]=v[sel,1];assert np.isfinite(grid[[0,-1],:]).all() and np.isfinite(grid[:,[0,-1]]).all()
    xmin,xmax=map(float,xs[[0,-1]]);zmin,zmax=map(float,zs[[0,-1]])
    H=json.loads((fsrc/'height.json').read_text());H['values']=np.asarray(H['values'])
    def ground(x,z):
        u=(x-xmin)/20;v=(z-zmin)/20
        if not (0<=u<=350 and 0<=v<=350):return float(sampled(H,x,z))
        i=min(349,int(u));j=min(349,int(v));s=u-i;t=v-j
        value=(grid[j,i]*(1-s)+grid[j,i+1]*s)*(1-t)+(grid[j+1,i]*(1-s)+grid[j+1,i+1]*s)*t
        return float(value) if np.isfinite(value) else float(sampled(H,x,z))
    axis=np.arange(-6000,6001,250,dtype=float);P=[];I=[]
    for inn,outer in [
      (np.column_stack((xs,grid[0,:],np.full(351,zmin))),np.column_stack((axis,sampled(H,axis,-6000),np.full(49,-6000)))),
      (np.column_stack((xs,grid[-1,:],np.full(351,zmax))),np.column_stack((axis,sampled(H,axis,6000),np.full(49,6000)))),
      (np.column_stack((np.full(351,xmin),grid[:,0],zs)),np.column_stack((np.full(49,-6000),sampled(H,-6000,axis),axis))),
      (np.column_stack((np.full(351,xmax),grid[:,-1],zs)),np.column_stack((np.full(49,6000),sampled(H,6000,axis),axis)))]:
        off=len(P);P.extend(inn.tolist()+outer.tolist());i=j=0
        while i<len(inn)-1 or j<len(outer)-1:
            if j==len(outer)-1 or (i<len(inn)-1 and (i+1)/(len(inn)-1)<=(j+1)/(len(outer)-1)):
                tri=[off+i,off+i+1,off+len(inn)+j];i+=1
            else:
                tri=[off+i,off+len(inn)+j+1,off+len(inn)+j];j+=1
            I.append(tri)
    p=np.asarray(P,dtype=float);ix=np.asarray(I);c=np.cross(p[ix[:,1]]-p[ix[:,0]],p[ix[:,2]]-p[ix[:,0]])
    ix[c[:,1]<0]=ix[c[:,1]<0][:,[0,2,1]];c=np.cross(p[ix[:,1]]-p[ix[:,0]],p[ix[:,2]]-p[ix[:,0]])
    assert np.all(c[:,1]>0);assert abs(c[:,1].sum()/2-(12000**2-7000**2))<1
    n=np.zeros_like(p)
    for k in range(3):np.add.at(n,ix[:,k],c)
    n/=np.linalg.norm(n,axis=1)[:,None]
    u=.5-(ORIGIN[0]+p[:,0]-116702)/80000;v=.5+(484399-(ORIGIN[1]-p[:,2]))/80000
    w=Writer([]);w.d['materials']=[{'name':'F bridge atlas placeholder','pbrMetallicRoughness':{'baseColorFactor':[.25,.25,.3,1]}}];mesh(w,'gap_ring',p,n,np.column_stack((u,v)),ix);w.write(out/'gap.glb')
    return ground,len(ix)
class Batch:
    dropped=0
    def __init__(self):self.p=[];self.n=[];self.uv=[];self.ix=[]
    def add(self,p,n,uv,ix):
        off=len(self.p);self.p.extend(p);self.n.extend([n]*len(p));self.uv.extend(uv);self.ix.extend(off+i for i in ix)
    def write(self,w,name,mat):
        if not self.ix:return
        p=np.asarray(self.p,dtype=np.float32);n=np.asarray(self.n,dtype=np.float32);ix=np.asarray(self.ix).reshape(-1,3)
        t=p[ix].astype(float);crosses=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]);dot=np.sum(crosses*n[ix[:,0]],axis=1)
        bad=dot<=0;assert not np.any(dot[bad]<-.02),'inverted geometry';Batch.dropped+=int(bad.sum());ix=ix[~bad]
        if len(ix):mesh(w,name,p,n,self.uv,ix,mat)
def volume(roof,wall,ring,y,h):
    # ring CCW RD => CCW upward normal in RH x/z-south.
    p=[(x-ORIGIN[0],y+h,ORIGIN[1]-z) for x,z in ring];n=len(p)
    roof.add(p,(0,1,0),[(a/15,c/15) for a,b,c in p],[k for i in range(1,n-1) for k in (0,i,i+1)])
    for i in range(n):
        a,b=p[i],p[(i+1)%n];dx=b[0]-a[0];dz=b[2]-a[2];l=math.hypot(dx,dz)
        if l<.01:continue
        # edge top->bottom->next bottom gives outward (-dz,0,dx) for upward ring.
        wall.add([a,(a[0],y,a[2]),(b[0],y,b[2]),b],(-dz/l,0,dx/l),[(0,0),(0,h/11.6),(l/12,h/11.6),(l/12,0)],[0,1,2,0,2,3])
def build(src,fsrc,carchive,dglb,eglb,fglb,out):
    ground,gaptri=terrain(src,fsrc,out)
    assert sha((src/'receipts.zip').read_bytes())==PIN
    receipts={x['tile']:x for x in json.load(gzip.open(src/'receipts.zip'))['layers'] if x['kind']=='pand'}
    assert len(receipts)==49
    with zipfile.ZipFile(carchive) as z:
        maps=[z.read(n) for n in ('roof.png','wall0.png','emission0.png','wall1.png','emission1.png')]
        (out/'C.glb').write_bytes(z.read('C_fixture_materials.glb'))
    w=Writer(maps);w.d['asset']['generator']='CC6 R09G BGT generalized flight volumes'
    # Roof snow color rather than stretching one fixture's photograph across unrelated roofs.
    w.d['materials'][0]={'name':'snow roofs provisional','pbrMetallicRoughness':{'baseColorFactor':[.52,.57,.65,1],'metallicFactor':0,'roughnessFactor':1}}
    counts=collections.Counter();seen=set();sources={}
    for path in sorted((src/'pand').glob('*.json.gz')):
        tile=path.name.split('.')[0];h=sha(path.read_bytes());assert h==receipts[tile]['sha256'];sources[tile]=h
        j=json.load(gzip.open(path));active=set(j['active_ids']);batches={}
        for f in j['features']:
            ident=f['properties']['lokaal_id']
            if ident not in active or ident in seen:continue
            seen.add(ident);g=f['geometry'];polys=g['coordinates'] if g['type']=='MultiPolygon' else [g['coordinates']] if g['type']=='Polygon' else []
            for poly in polys:
                if not poly:continue
                ring=hull(poly[0])
                if len(ring)<3:counts['degenerate']+=1;continue
                xs,zs=zip(*ring);bounds=(min(xs),min(zs),max(xs),max(zs))
                if not in_box(bounds,REAL) or any(intersects(bounds,b) for b in [CORE,*FIXTURES]):counts['boundary_or_owned']+=1;continue
                x=sum(xs)/len(xs);z=sum(zs)/len(zs);lx=x-ORIGIN[0];lz=ORIGIN[1]-z;zone='B_provisional' if max(abs(lx),abs(lz))<=750 else 'C' if max(abs(lx),abs(lz))<=1500 else 'D' if max(abs(lx),abs(lz))<=3500 else 'E'
                area=abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(ring,ring[1:]+ring[:1])))/2
                if area<4:counts['tiny']+=1;continue
                rnd=int(sha(ident.encode())[:8],16);height=(3.3 if area<25 else 6.4 if area<190 else 10.2 if area<900 else 13.5)+((rnd%5)-2)*.65
                # A physically plausible placeholder height, not AHN.
                y=ground(lx,lz)-.35
                roof,wall=batches.setdefault(zone,(Batch(),Batch()));volume(roof,wall,ring,y,height);counts[zone]+=1
        for zone,(roof,wall) in batches.items():roof.write(w,f'{zone}_{tile}_roof',0);wall.write(w,f'{zone}_{tile}_wall',1)
        print(tile,dict(counts),flush=True)
    assert set(sources)==set(receipts)
    # Legacy city outside BGT extent only; no replacement inside real source.
    rows=np.fromfile(src/'city-proxy.bin',dtype='<f4').reshape(-1,6);batches={}
    for xo,zo,width,depth,hh,angle in rows:
        x=116702-float(xo);z=484399-float(zo);lx=x-ORIGIN[0];lz=ORIGIN[1]-z
        if max(abs(lx),abs(lz))>5900 or min(width,depth,hh)<=0:continue
        co,si=math.cos(angle),math.sin(angle)
        ring=[(x+u*co-v*si,z+u*si+v*co) for u,v in [(-width/2,-depth/2),(width/2,-depth/2),(width/2,depth/2),(-width/2,depth/2)]]
        a,b=zip(*ring);bounds=(min(a),min(b),max(a),max(b))
        if intersects(bounds,REAL):continue
        key=(int(lx//1000),int(lz//1000));roof,wall=batches.setdefault(key,(Batch(),Batch()));volume(roof,wall,ring,ground(lx,lz)-.3,min(float(hh),100));counts['legacy_E']+=1
    for (x,z),(roof,wall) in batches.items():roof.write(w,f'E_legacy_{x}_{z}_roof',0);wall.write(w,f'E_legacy_{x}_{z}_wall',1)
    w.write(out/'city.glb')
    for s,n in [(dglb,'D.glb'),(eglb,'E.glb'),(fglb,'F.glb')]: (out/n).write_bytes(s.read_bytes())
    files={}
    for p in sorted(out.glob('*.glb')):
        d,b=load(p);tri=sum(d['accessors'][t['indices']]['count']//3 if 'indices' in t else d['accessors'][t['attributes']['POSITION']]['count']//3 for m in d['meshes'] for t in m['primitives'])
        files[p.name]={'sha256':sha(p.read_bytes()),'bytes':p.stat().st_size,'triangles':tri,'nodes':len(d['nodes'])}
    r={'revision':'R09G','scope':'assembled flight candidate, not final scene','source_evidence_sha256':PIN,'BGT_tiles_sha256':sources,'origin_rd':ORIGIN.tolist(),'counts':dict(counts),'gap_triangles':gaptri,'removed_float_degenerate_triangles':Batch.dropped,'files':files,'limitations':['BGT convex hulls generalized; holes removed, bbox exclusions may leave border voids','all expansion BGT heights provisional, terrain base sampled from 20m grid; no measured roof height outside fixtures','legacy E cluster alignment approximate','weather, cloud formations, final models, hero assets and final route pending','native and visual NOT_RUN']}
    (out/'report.json').write_text(json.dumps(r,indent=2)+'\n')
    arc=out/'CC6_R09G_FLIGHT_ASSETS_R02.zip'
    with zipfile.ZipFile(arc,'x',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for n in ['report.json',*files]:z.write(out/n,n)
    print(json.dumps({**r,'BGT_tiles_sha256':len(sources),'archive_sha256':sha(arc.read_bytes())},indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ['src','fsrc','carchive','dglb','eglb','fglb','out']:p.add_argument(n,type=Path)
    a=p.parse_args();build(**vars(a))
