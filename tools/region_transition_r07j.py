#!/usr/bin/env python3
"""CPU partial world assembly: replace accepted 200 m ownership regions in R05,
conform supported coarse boundary edges to immutable R07I detail edges.
No extrapolation into absent coarse support, no water/ground height invention.
"""
import argparse, collections, hashlib, json, pathlib as P, struct, zipfile, platform, io
import numpy as np

BASE='4c453b1f4bb7b8a754609a0f6537054cf74717c3'
ORIGIN=(116736.927,484336.787)
EXPECTED={'region':'adc1f9c866a7f7e64ad72e8421f4ef42b4f866143dbf551184e71f47d30fe9e8','R07G':'0b46c9f849390b075e3a2851252b7704862ab0c8cc822ba2564f11b3cc526e25','R07H':'817096c599356638d485d796edf7bf40adf6cf40d1894b72f2190d7d39a0dbc1','R07I':'bc1d2a8b0b61f4d36a348ad96524b4e1fbf6e817d42f9bef28f1174587c280df'}
ARCHIVES={'R07G':'1VwUNUXd05eSbJQWqInrEVgw_CrmzTmj-','R07H':'1vmcO3Yh5yhs2rdInlddu0TpPk0waX1Cb','R07I':'1i7pUQXzbVZY-RFjTtdl0ypy4aOc69KD0'}

def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def f32(x):return float(np.float32(x))
def xz(p):return (float(p[0]),float(p[2]))
def seg(a,b):return tuple(sorted((tuple(map(float,a)),tuple(map(float,b)))))
def edges(f):return np.sort(np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]),axis=1)
def boundary(f):
    e,c=np.unique(edges(f),axis=0,return_counts=True);need(not len(c) or c.max()<=2,'nonmanifold');return e[c==1]
def area2(v,f):
    q=v[f].astype(np.float64);a=q[:,1]-q[:,0];b=q[:,2]-q[:,0];return a[:,2]*b[:,0]-a[:,0]*b[:,2]
def glb(raw):
    magic,ver,total,n,t=struct.unpack_from('<5I',raw);need((magic,ver,total,t)==(0x46546c67,2,len(raw),0x4e4f534a),'GLB header');j=json.loads(raw[20:20+n]);size,typ=struct.unpack_from('<2I',raw,20+n);need(typ==0x004e4942 and 28+n+size==len(raw),'GLB BIN');return j,raw[28+n:]
def read(j,b,k):
    a=j['accessors'][k];v=j['bufferViews'][a['bufferView']];n={'SCALAR':1,'VEC2':2,'VEC3':3}[a['type']];dt=np.dtype({5126:'<f4',5123:'<u2',5125:'<u4'}[a['componentType']]);need('sparse' not in a and v.get('byteStride',n*dt.itemsize)==n*dt.itemsize,'packed accessor');return np.frombuffer(b,dtype=dt,count=a['count']*n,offset=v.get('byteOffset',0)+a.get('byteOffset',0)).reshape(-1,n).copy()
def mesh(j,b,m):
    p=m['primitives'][0];need(len(m['primitives'])==1 and p.get('mode',4)==4,'triangles');return read(j,b,p['attributes']['POSITION']),read(j,b,p['attributes']['TEXCOORD_0']),read(j,b,p['indices']).reshape(-1,3)
def append(j,b,a,target):
    while len(b)%4:b.append(0)
    off=len(b);a=np.ascontiguousarray(a);b.extend(a.tobytes());v=len(j['bufferViews']);j['bufferViews'].append({'buffer':0,'byteOffset':off,'byteLength':a.nbytes,'target':target});k=len(j['accessors']);q={'bufferView':v,'componentType':5126 if a.dtype==np.float32 else 5125,'count':len(a),'type':{1:'SCALAR',2:'VEC2',3:'VEC3'}[a.shape[1]]}
    if target==34962 and a.shape[1]==3:q.update(min=a.min(0).tolist(),max=a.max(0).tolist())
    j['accessors'].append(q);return k
def pack(j,b):
    j['buffers'][0]['byteLength']=len(b);h=json.dumps(j,separators=(',',':'),allow_nan=False).encode();h+=b' '*(-len(h)%4);b+=b'\0'*(-len(b)%4);return struct.pack('<5I',0x46546c67,2,28+len(h)+len(b),len(h),0x4e4f534a)+h+struct.pack('<2I',len(b),0x004e4942)+b

def run(paths,out):
    for k,p in paths.items():need(sha(p.read_bytes())==EXPECTED[k],k+' input hash')
    zz={k:zipfile.ZipFile(paths[k]) for k in ARCHIVES};idx=json.loads(zz['R07I'].read('mesh_index.json'));cores=idx['cores'];groups={tuple(map(int,c['group'].split('_'))) for c in cores};need(len(groups)==26 and len(cores)==104,'accepted group set');need(all(sum(c['group']==f'{x}_{y}' for c in cores)==4 for x,y in groups),'four cores/group')
    # Each external side is indexed by exact float32 line and 20 m interval.
    exposed={};fine_edges=set();targets=collections.defaultdict(set);fine_faces=0;fine_area=0.;group_area=collections.defaultdict(float)
    sides=[(-200,0,0,'west'),(200,0,0,'east'),(0,-200,2,'south'),(0,200,2,'north')]
    for c in cores:
        x,y=map(int,c['group'].split('_'));source='R07I' if c['source']=='R07I_PATCH' else c['source'];need(source in zz,'archive kind');raw=zz[source].read(c['entry']);need(sha(raw)==c['sha256'],'core hash '+c['entry']);j,b=glb(raw);v,uv,f=mesh(j,b,j['meshes'][0]);ar=area2(v,f);need((ar>0).all(),'fine face winding');fine_faces+=len(f);fine_area+=ar.sum()/2;group_area[(x,y)]+=ar.sum()/2
        lo=(f32(x-ORIGIN[0]),f32(ORIGIN[1]-y-200));hi=(f32(x+200-ORIGIN[0]),f32(ORIGIN[1]-y));need((v[:,0]>=lo[0]).all() and (v[:,0]<=hi[0]).all() and (v[:,2]>=lo[1]).all() and (v[:,2]<=hi[1]).all(),'fine outside owned region')
        be=boundary(f)
        for dx,dy,axis,name in sides:
            if (x+dx,y+dy) in groups:continue
            val={'west':lo[0],'east':hi[0],'south':hi[1],'north':lo[1]}[name];other=2-axis
            for a,b0 in v[be[np.all(v[be,axis]==val,axis=1)]]:
                s=seg(a,b0);fine_edges.add(s);key=(axis,val);exposed.setdefault(key,[]).append((float(min(a[other],b0[other])),float(max(a[other],b0[other])),s));targets[xz(a)].add(float(a[1]));targets[xz(b0)].add(float(b0[1]))
    # Fine coordinates are immutable. Only unique heights may be propagated.
    conflict={k for k,q in targets.items() if len(q)!=1};target={k:next(iter(q)) for k,q in targets.items() if len(q)==1}
    print('Fine',fine_faces,'faces;',len(fine_edges),'exposed edges;',len(conflict),'conflicting exposed vertices',flush=True)
    j,old=glb(paths['region'].read_bytes());binbuf=bytearray(old);origfaces=removed=0;removed_area=0.;changed=[];coarse_edges=set();coarse_support=set();newcoarse_area=0.;origarea=0.;max_delta=0.;coarse_orig_positions={};coarse_new_positions={}
    for m in j['meshes']:
        name=m['name'];v,uv,f=mesh(j,old,m);origfaces+=len(f);ar=area2(v,f);need((ar>0).all(),'coarse winding');origarea+=ar.sum()/2
        rd=np.stack([v[:,0].astype(float)+ORIGIN[0],ORIGIN[1]-v[:,2].astype(float)],axis=1);grid=np.rint(rd/20).astype(np.int64)*20;need(np.max(np.abs(grid-rd))<.001,'coarse grid identity');tri=grid[f];mins=tri.min(1);maxs=tri.max(1);need(((maxs-mins)==20).all(),'coarse cell extent');owners=(mins//200)*200;cut=np.array([tuple(x) in groups for x in owners]);removed+=int(cut.sum());removed_area+=ar[cut].sum()/2;f=f[~cut];before=len(f)
        if not len(f):raise ValueError('empty coarse tile requires explicit handling')
        # Only exposed coarse edges supported by an existing triangle are split.
        be=boundary(f);splits={};matched_points=set();supported=[]
        for ai,bi in be:
            a,b0=v[ai],v[bi];axis=0 if a[0]==b0[0] else 2 if a[2]==b0[2] else None
            if axis is None:continue
            other=2-axis;key=(axis,float(a[axis]));ranges=exposed.get(key,[])
            if not ranges:continue
            l,h=sorted([float(a[other]),float(b0[other])]);points={}
            for low,high,s in ranges:
                if min(h,high)-max(l,low)<=0:continue
                # Grid aligned 20 m boundary; no fine edge may cross an interior coarse endpoint.
                if low<l or high>h:raise ValueError('fine edge crosses coarse lattice endpoint')
                if any(xz(p) in conflict for p in s):continue
                for p in s:points[p[other]]=p;matched_points.add(xz(p))
                supported.append(s)
            if points:splits[(int(ai),int(bi))]=sorted(points.values(),key=lambda p:p[other],reverse=bool(a[other]>b0[other]))
        # Map only vertices with matching accepted fine edge support. All tile copies of the same
        # existing boundary vertex are handled identically through the global target map below.
        if cut.any() or splits: changed.append({'tile':name,'removed_faces':int(cut.sum()),'before_transition_faces':before,'split_edges':len(splits)})
        coarse_support.update(supported)
        # Store pending records for a second pass so shared coarse tile corners are updated consistently.
        coarse_orig_positions[name]=(v,uv,f,splits,cut,ar)
    supported_points={xz(p) for s in coarse_support for p in s};need(not supported_points&conflict,'ambiguous supported height')
    for m in j['meshes']:
        name=m['name'];v,uv,f,splits,cut,ar=coarse_orig_positions[name];vv=v.tolist();tt=uv.tolist();updated=0;initial=v.copy()
        for i,p in enumerate(v):
            k=xz(p)
            if k in supported_points and float(p[1])!=target[k]:
                max_delta=max(max_delta,abs(float(p[1])-target[k]));vv[i][1]=target[k];updated+=1
        # New boundary vertices have exact detail height; UVs interpolate within the original coarse edge.
        split_ids={}
        for (a,b),pp in splits.items():
            va,vb=v[a],v[b];ax=2 if va[0]==vb[0] else 0;ids=[]
            for p in pp:
                if xz(p)==xz(va) or xz(p)==xz(vb):continue
                t=(p[ax]-float(va[ax]))/(float(vb[ax])-float(va[ax]));need(0<t<1,'split location');ids.append(len(vv));vv.append(list(p));tt.append(((1-t)*uv[a].astype(float)+t*uv[b].astype(float)).tolist())
            split_ids[a,b]=ids
        ff=[];nfan=0
        for face in f:
            ring=[]
            for a,b in zip(face,np.roll(face,-1)):
                a,b=int(a),int(b);ring.append(a);ring.extend(split_ids.get((a,b),split_ids.get((b,a),[])[::-1]))
            if len(ring)==3:ff.append(ring);continue
            centre=len(vv);vv.append(initial[face].astype(float).mean(0).tolist());tt.append(uv[face].astype(float).mean(0).tolist());ff.extend([[centre,a,b] for a,b in zip(ring,ring[1:]+ring[:1])]);nfan+=1
        vnew=np.asarray(vv,dtype=np.float32);unew=np.asarray(tt,dtype=np.float32);fnew=np.asarray(ff,dtype=np.uint32);aa=area2(vnew,fnew);need((aa>0).all(),'coarse transition winding');newcoarse_area+=aa.sum()/2;need(abs(aa.sum()-area2(v,f).sum())<.005,'tile planar area conservation');need(np.array_equal(vnew[:len(v),[0,2]],v[:,[0,2]]) and np.array_equal(unew[:len(uv)],uv),'original XZ/UV unchanged')
        # All new triangles are subdivisions of original retained faces, hence no overlap with selected detail groups.
        if cut.any() or updated or nfan:
            p=m['primitives'][0];p['attributes']['POSITION']=append(j,binbuf,vnew,34962);p['attributes']['TEXCOORD_0']=append(j,binbuf,unew,34962);p['indices']=append(j,binbuf,fnew.reshape(-1,1),34963)
            row=next((x for x in changed if x['tile']==name),None)
            if row is None:row={'tile':name,'removed_faces':0,'before_transition_faces':len(f),'split_edges':0};changed.append(row)
            row.update(updated_coarse_vertices=updated,fan_faces=nfan,after_faces=len(fnew))
        be=boundary(fnew)
        coarse_edges.update(seg(*vnew[e]) for e in be if xz(vnew[e[0]]) in supported_points and xz(vnew[e[1]]) in supported_points)
        coarse_new_positions[name]=(vnew,unew,fnew)
    exact=fine_edges&coarse_edges;need(coarse_support<=exact,'supported seam did not become exact');need(abs(origarea-removed_area-newcoarse_area)<.03,'regional planar area conservation')
    unmatched=fine_edges-exact
    length=lambda s:float(np.linalg.norm(np.array(s[1])[[0,2]]-np.array(s[0])[[0,2]]))
    out.mkdir(parents=True,exist_ok=False);data=pack(j,binbuf);(out/'region_coarse_cut.glb').write_bytes(data);jj,bb=glb(data);need(bb[:len(old)]==old,'original buffer modified');need(len(jj['meshes'])==49,'region mesh count');need(jj['images']==j['images'],'texture references')
    for m in jj['meshes']:
        v,u,f=mesh(jj,bb,m);a,b,c=coarse_new_positions[m['name']];need(np.array_equal(v,a) and np.array_equal(u,b) and np.array_equal(f,c),'output readback '+m['name'])
    report={'base_ref':BASE,'script_sha256':sha(P.Path(__file__).read_bytes()),'environment':{'python':platform.python_version(),'numpy':np.__version__},'inputs':EXPECTED,'status':'INCONCLUSIVE','scope':'partial integrated CPU geometry candidate; no final terrain, no water levels, no native test','groups':len(groups),'fine_cores':len(cores),'fine_faces':fine_faces,'fine_land_area_m2':fine_area,'coarse_faces_before':origfaces,'coarse_faces_removed':removed,'coarse_faces_after':sum(len(f) for v,u,f in coarse_new_positions.values()),'coarse_area_removed_m2':removed_area,'coarse_area_remaining_m2':newcoarse_area,'coarse_changed_tiles':changed,'max_coarse_boundary_y_change_m':max_delta,'fine_exposed_edges':len(fine_edges),'exact_transition_edges':len(exact),'unmatched_transition_edges':len(unmatched),'exact_transition_length_m':sum(map(length,exact)),'unmatched_transition_length_m':sum(map(length,unmatched)),'conflicting_exposed_vertices':len(conflict),'unmatched_edges_local':sorted(unmatched),'known_internal_seam':json.loads(zz['R07I'].read('report.json'))['unresolved_seams'],'missing_groups':idx['missing_groups'],'criteria':{'input_hashes':'PASS','exclusive_coarse_detail_ownership':'PASS','coarse_projected_area_preserved_outside_removed_cells':'PASS','supported_boundary_exact':'PASS','full_transition':'INCONCLUSIVE' if unmatched else 'PASS','original_binary_retained':'PASS','readback':'PASS','native':'NOT_RUN','water':'INCONCLUSIVE'},'coarse_output':{'file':'region_coarse_cut.glb','bytes':len(data),'sha256':sha(data)}}
    (out/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');(out/'world_index.json').write_text(json.dumps({'schema':1,'status':'CANDIDATE_PARTIAL','rd_origin':ORIGIN,'axes':'RH X east Y up Z south','coarse':report['coarse_output'],'detail_index':{'archive_id':ARCHIVES['R07I'],'archive_sha256':EXPECTED['R07I'],'entry':'mesh_index.json'},'missing_groups':idx['missing_groups'],'unmatched_transition_length_m':report['unmatched_transition_length_m'],'native':'NOT_RUN'},indent=2)+'\n');print({k:v for k,v in report.items() if k not in ('unmatched_edges_local','coarse_changed_tiles')},flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();[p.add_argument('--'+k,required=True,type=P.Path) for k in EXPECTED];p.add_argument('--out',required=True,type=P.Path);a=p.parse_args();run({k:getattr(a,k) for k in EXPECTED},a.out)
