#!/usr/bin/env python3
"""Independent planar overlap and boundary readback using trimesh and Shapely."""
import argparse, collections, hashlib, io, json, pathlib as P, zipfile, platform
import numpy as np, shapely, trimesh

def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def seg(a,b):return tuple(sorted((tuple(map(float,a)),tuple(map(float,b)))))
def edges(m):
    e,c=np.unique(np.sort(m.edges,axis=1),axis=0,return_counts=True);need(c.max()<=2,'nonmanifold');return m.vertices[e[c==1]]
def run(root,archives,original):
    r=json.loads((root/'report.json').read_text());need(sha((root/r['coarse_output']['file']).read_bytes())==r['coarse_output']['sha256'],'coarse hash');need(sha(original.read_bytes())==r['inputs']['region'],'original hash');old=trimesh.load(original,force='scene',process=False);new=trimesh.load(root/r['coarse_output']['file'],force='scene',process=False)
    zz={k:zipfile.ZipFile(v) for k,v in archives.items()};need(all(sha(p.read_bytes())==r['inputs'][k] for k,p in archives.items()),'archive hashes');idx=json.loads(zz['R07I'].read('mesh_index.json'));groups={tuple(map(int,c['group'].split('_'))) for c in idx['cores']};ox,oy=idx['origin_rd'];rd=lambda x,y:(float(np.float32(x-ox)),float(np.float32(oy-y)));bounds={g:shapely.box(*[rd(g[0],g[1]+200)[0],rd(g[0],g[1]+200)[1],rd(g[0]+200,g[1])[0],rd(g[0]+200,g[1])[1]]) for g in groups};area=shapely.union_all(list(bounds.values()));shapely.prepare(area)
    # Strictly no positive-area intersection of coarse triangles with any selected group rectangle.
    intersections=0.;coarse_edges=set();coarse_faces=0;unchanged=0;changed=0
    for name,m in new.geometry.items():
        need((m.face_normals[:,1]>0).all(),'coarse normals');coarse_faces+=len(m.faces);tri=shapely.polygons(m.vertices[m.faces][:,:,[0,2]]);hits=shapely.intersects(tri,area)
        intersections+=float(shapely.area(shapely.intersection(tri[hits],area)).sum());coarse_edges.update(seg(*e) for e in edges(m));o=old.geometry[name];need(np.array_equal(np.asarray(m.visual.material.baseColorTexture),np.asarray(o.visual.material.baseColorTexture)),'texture pixels changed')
        if np.array_equal(m.vertices,o.vertices) and np.array_equal(m.faces,o.faces) and np.array_equal(m.visual.uv,o.visual.uv):unchanged+=1
        else:changed+=1
    need(intersections==0,'coarse/detail overlap');need(coarse_faces==r['coarse_faces_after'] and len(new.geometry)==49,'coarse count')
    fine_edges=set();fine_faces=0;fine_overlap=0.;seen=set()
    for c in idx['cores']:
        kind='R07I' if c['source']=='R07I_PATCH' else c['source'];raw=zz[kind].read(c['entry']);need(sha(raw)==c['sha256'],'detail identity');key=(c['group'],c['core']);need(key not in seen,'duplicate core');seen.add(key);m=trimesh.load(io.BytesIO(raw),file_type='glb',force='mesh',process=False);need((m.face_normals[:,1]>0).all(),'fine normals');fine_faces+=len(m.faces)
        x,y=map(int,c['group'].split('_'));off={'SW':(0,0),'SE':(100,0),'NW':(0,100),'NE':(100,100)}[c['core']];cx,cy=x+off[0],y+off[1];lo=rd(cx,cy+100);hi=rd(cx+100,cy);p=m.vertices;need((p[:,0]>=lo[0]).all() and (p[:,0]<=hi[0]).all() and (p[:,2]>=lo[1]).all() and (p[:,2]<=hi[1]).all(),'core ownership overlap')
        e=edges(m)
        for dx,dy,axis,val in [(-200,0,0,rd(x,y)[0]),(200,0,0,rd(x+200,y)[0]),(0,-200,2,rd(x,y)[1]),(0,200,2,rd(x,y+200)[1])]:
            if (x+dx,y+dy) not in groups:fine_edges.update(seg(*q) for q in e[np.all(e[:,:,axis]==val,axis=1)])
    exact=fine_edges&coarse_edges;need(len(exact)==r['exact_transition_edges'] and len(fine_edges)==r['fine_exposed_edges'] and fine_faces==r['fine_faces'],'independent seam accounting');need(set(map(lambda s:seg(*s),r['unmatched_edges_local']))==fine_edges-exact,'unmatched edge inventory')
    out={'status':'PASS','scope':'independent geometry readback and ownership only, not full terrain or native acceptance','environment':{'python':platform.python_version(),'trimesh':trimesh.__version__,'shapely':shapely.__version__},'script_sha256':sha(P.Path(__file__).read_bytes()),'coarse_detail_overlap_m2':intersections,'detail_cores_unique':len(seen),'coarse_meshes':49,'coarse_meshes_unchanged':unchanged,'coarse_meshes_changed':changed,'coarse_faces':coarse_faces,'detail_faces':fine_faces,'exact_transition_edges':len(exact),'unmatched_transition_edges':len(fine_edges-exact),'texture_pixels_unchanged':'PASS','native':'NOT_RUN'};print(json.dumps(out,indent=2));(root/'validation.json').write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=P.Path);p.add_argument('--original',type=P.Path,required=True);[p.add_argument('--'+k,type=P.Path,required=True) for k in ('R07G','R07H','R07I')];a=p.parse_args();run(a.root,{k:getattr(a,k) for k in ('R07G','R07H','R07I')},a.original)
