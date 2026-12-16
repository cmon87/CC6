#!/usr/bin/env python3
"""Reconcile indexed, already validated group outputs without resampling terrain.
Reject missing support, topology conflicts and height deltas beyond R07C's 1e-6 m gate.
Only the copied GLB position Y values may change, never source rasters or originals.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile
import platform
import resource
import numpy as np

INDEX_SHA = '7aa738ebb1d0d5eceec6ac4c8e057d345ddc0b5031085adcdbc02289b28a498f'
ORIGIN = (116736.927, 484336.787)
HEIGHT_LIMIT = 1e-6
CORES = ('SW', 'SE', 'NW', 'NE')


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def load(path):
    return json.loads(Path(path).read_text())


def write(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, allow_nan=False) + '\n')


class Mesh:
    def __init__(self, path):
        self.path = Path(path)
        raw = self.path.read_bytes()
        magic, version, length = struct.unpack_from('<4sII', raw)
        need((magic, version, length) == (b'glTF', 2, len(raw)), 'GLB header')
        n, kind = struct.unpack_from('<II', raw, 12)
        need(kind == 0x4e4f534a, 'JSON chunk')
        self.doc = json.loads(raw[20:20+n])
        m, kind = struct.unpack_from('<II', raw, 20+n)
        need(kind == 0x004e4942 and 28+n+m == len(raw), 'BIN chunk')
        self.bin = bytearray(raw[28+n:])
        d = self.doc
        need(len(d['meshes']) == 1 and len(d['meshes'][0]['primitives']) == 1, 'single group core mesh')
        need(all(not any(k in node for k in ('matrix','translation','rotation','scale')) for node in d['nodes']), 'unexpected transform')
        p = d['meshes'][0]['primitives'][0]
        need(p.get('mode',4) == 4 and set(p['attributes']) == {'POSITION','TEXCOORD_0'}, 'group core attribute contract')
        self.pos_id = p['attributes']['POSITION']
        self.v = self.access(self.pos_id, '<f4', 'VEC3', 3, 5126)
        ix = d['accessors'][p['indices']]['componentType']
        need(ix in (5123,5125), 'index component')
        self.f = self.access(p['indices'], '<u2' if ix == 5123 else '<u4', 'SCALAR', 1, ix).reshape(-1,3)
        need(np.isfinite(self.v).all() and self.f.max() < len(self.v), 'mesh data')
        e = np.sort(np.concatenate([self.f[:,[0,1]],self.f[:,[1,2]],self.f[:,[2,0]]]), axis=1)
        e,c = np.unique(e, axis=0, return_counts=True)
        need(c.max() <= 2, 'nonmanifold core')
        self.boundary = e[c == 1]
        self.check_faces()

    def access(self, idx, dtype, typ, dim, component):
        a = self.doc['accessors'][idx]
        b = self.doc['bufferViews'][a['bufferView']]
        need(a['type'] == typ and a['componentType'] == component and b['buffer'] == 0 and 'byteStride' not in b and 'sparse' not in a, 'accessor layout')
        offset = b.get('byteOffset',0) + a.get('byteOffset',0)
        size = np.dtype(dtype).itemsize * dim * a['count']
        need(offset+size <= b.get('byteOffset',0)+b['byteLength'] <= len(self.bin), 'accessor bounds')
        return np.frombuffer(self.bin, dtype=dtype, count=dim*a['count'], offset=offset).reshape(-1,dim)

    def check_faces(self):
        q = self.v[self.f].astype(np.float64)
        cross = np.cross(q[:,1]-q[:,0], q[:,2]-q[:,0])[:,1]
        need((cross > 0).all(), 'degenerate or downward face')

    def edge(self, axis, val):
        val = np.float32(val)
        vertices = set(map(tuple,self.v[self.v[:,axis] == val].tolist()))
        es = self.boundary[np.all(self.v[self.boundary,axis] == val, axis=1)]
        segments = {tuple(sorted(map(tuple,self.v[e].tolist()))) for e in es}
        return vertices,segments

    def save(self, path):
        self.check_faces()
        a = self.doc['accessors'][self.pos_id]
        a['min'] = self.v.min(axis=0).tolist()
        a['max'] = self.v.max(axis=0).tolist()
        j = json.dumps(self.doc,separators=(',',':'),allow_nan=False).encode()
        j += b' ' * (-len(j)%4)
        raw = struct.pack('<4sII',b'glTF',2,28+len(j)+len(self.bin)) + struct.pack('<II',len(j),0x4e4f534a) + j + struct.pack('<II',len(self.bin),0x004e4942) + self.bin
        Path(path).write_bytes(raw)


def horizontal(edge):
    v,s = edge
    d = {(x,z):y for x,y,z in v}
    need(len(d)==len(v),'multiple heights at one horizontal vertex')
    return d,{tuple(sorted((x,z) for x,y,z in pair)) for pair in s}


def group_edge(meshes, group, side, rd):
    core = {'west':('SW','NW'),'east':('SE','NE'),'south':('SW','SE'),'north':('NW','NE')}[side]
    axis = 0 if side in ('west','east') else 2
    val = rd-ORIGIN[0] if axis==0 else ORIGIN[1]-rd
    v,s=set(),set()
    for c in core:
        a,b=meshes[group,c].edge(axis,val)
        v.update(a);s.update(b)
    return v,s


def run(index_path, groups, out, selected):
    need(sha(index_path)==INDEX_SHA,'accepted index identity')
    with gzip.open(index_path,'rt') as f:
        index=json.load(f)
    need(index['origin_rd']==list(ORIGIN),'RD origin')
    selected=sorted(set(selected))
    need(0 < len(selected) <= 16 and all(g in index['jobs'] for g in selected),'1 to 16 indexed groups required')
    reports={};meshes={};ownership={};seen=set();receipt_hashes={}
    for group in selected:
        root=groups/group
        report=load(root/'report.json')
        need(report['status']=='PASS' and report['bbox_rd']==index['jobs'][group]['bbox_rd'],'group receipt')
        need(all(sha(root/k)==v for k,v in report['outputs'].items()),'group output hash')
        expected=set(index['jobs'][group]['building_ids'])
        records=load(root/'ownership.json')
        own={o['id'] for o in records if o['id'] in expected}
        need(own==expected and not seen&own,'canonical building ownership')
        seen.update(own);ownership[group]=len(own);reports[group]=report;receipt_hashes[group]=sha(root/'report.json')
        for core in CORES:
            meshes[group,core]=Mesh(root/(core+'.glb'))
    # Compare independently decoded edges against the index's actual neighbour graph.
    links=[];shared={}
    for e in index['shared_group_edges']:
        a,b=e['a'],e['b']
        if a not in reports or b not in reports:
            continue
        sa,sb=('east','west') if e['axis']=='x' else ('north','south')
        va,ea=horizontal(group_edge(meshes,a,sa,e['rd']))
        vb,eb=horizontal(group_edge(meshes,b,sb,e['rd']))
        need(va.keys()==vb.keys() and ea==eb,'horizontal seam topology conflict: '+a+' '+b)
        ds=[abs(va[k]-vb[k]) for k in va]
        need(max(ds,default=0)<=HEIGHT_LIMIT,'height seam conflict: '+a+' '+b)
        for k in va:
            d=shared.setdefault(k,{})
            for g,y in ((a,va[k]),(b,vb[k])):
                need(g not in d or d[g]==y,'inconsistent group corner')
                d[g]=y
        links.append({'a':a,'b':b,'side_a':sa,'side_b':sb,'rd':e['rd'],'vertices':len(va),'segments':len(ea),'before_max_m':max(ds,default=0)})
    # A vertex touching multiple seams uses one globally consistent canonical value.
    targets={k:d[min(d)] for k,d in shared.items()}
    need(all(max(d.values())-min(d.values())<=HEIGHT_LIMIT for d in shared.values()),'corner height conflict')
    identity={'script_sha256':sha(__file__),'index_sha256':INDEX_SHA,'source_receipts':receipt_hashes,'groups':selected}
    if out.exists():
        saved=load(out/'report.json')
        need(saved['status']=='PASS' and saved['identity']==identity,'existing output identity conflict')
        need(all(sha(out/c['group']/(c['core']+'.glb'))==c['sha256'] for c in saved['changes']),'existing output hash conflict')
        print('RESUME PASS: immutable reconciled output verified',flush=True)
        return
    out.parent.mkdir(parents=True,exist_ok=True)
    work=Path(tempfile.mkdtemp(prefix=out.name+'.partial-',dir=out.parent))
    changes=[]
    for (g,c),m in meshes.items():
        path=work/g/(c+'.glb');path.parent.mkdir(exist_ok=True)
        before=m.v.copy();n=0
        for i,(x,y,z) in enumerate(before.tolist()):
            target=targets.get((x,z))
            if target is not None and g in shared[x,z] and y!=target:
                need(abs(y-target)<=HEIGHT_LIMIT,'canonical height delta')
                m.v[i,1]=target;n+=1
        if n:
            m.save(path)
        else:
            shutil.copyfile(m.path,path)
        check=Mesh(path)
        need(np.array_equal(before[:,[0,2]],check.v[:,[0,2]]) and np.array_equal(m.f,check.f) and np.array_equal(m.v,check.v),'post-write position/index readback')
        need(np.max(np.abs(before[:,1]-check.v[:,1]))<=HEIGHT_LIMIT,'post-write height delta')
        # BIN data other than Y positions must match byte-for-byte, including textures and UVs.
        original=Mesh(m.path);restored=check.v.copy();check.v[:,1]=original.v[:,1]
        need(check.bin==original.bin,'non-height binary change')
        check.v[:]=restored
        meshes[g,c]=check
        changes.append({'group':g,'core':c,'vertices_changed':n,'sha256':sha(path),'faces':len(check.f)})
    for e in links:
        need(group_edge(meshes,e['a'],e['side_a'],e['rd'])==group_edge(meshes,e['b'],e['side_b'],e['rd']),'post-write exact seam')
        e['after_exact']=True
    internal=0
    for g in selected:
        x0,y0,x1,y1=index['jobs'][g]['bbox_rd']
        x=(x0+x1)/2-ORIGIN[0];z=ORIGIN[1]-(y0+y1)/2
        for a,b,axis,val in [('SW','SE',0,x),('NW','NE',0,x),('SW','NW',2,z),('SE','NE',2,z)]:
            need(meshes[g,a].edge(axis,val)==meshes[g,b].edge(axis,val),'post-write internal core seam')
            internal+=1
    result={'identity':identity,'environment':{'python':platform.python_version(),'numpy':np.__version__},'max_rss_mib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,'internal_core_seams_exact':internal,'status':'PASS','scope':'selected group seams/ownership only; no coarse transition or native acceptance','index_sha256':INDEX_SHA,'height_limit_m':HEIGHT_LIMIT,'groups':selected,'ownership':ownership,'unique_owned_buildings':len(seen),'links':links,'unique_shared_vertices':len(shared),'changes':changes,'native':'NOT_RUN','regional_integration':'NOT_RUN'}
    write(work/'report.json',result)
    work.rename(out)
    print(json.dumps(result,indent=2),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('index',type=Path);p.add_argument('groups',type=Path);p.add_argument('out',type=Path);p.add_argument('--group',action='append',required=True);a=p.parse_args()
    print('R07G: verify indexed group contracts; immutable originals',flush=True)
    run(a.index,a.groups,a.out,a.group)
