"""One precisely scoped R08 seam candidate; never write to the source archive."""
import argparse
import hashlib
import json
import struct
import zipfile
from collections import Counter
from pathlib import Path
from world_zones_r09a import SOURCES, read_glb, require, sha

VERTEX=218935
OLD=(463.072998046875,-0.34766173362731934,-63.2130012512207)
NEW=(OLD[0],-0.34755319356918335,OLD[2])
OTHER=(461.072998046875,-0.339908242225647,-63.2130012512207)


def edge(a,b): return tuple(sorted((a,b)))


def repair(raw):
    pos,idx=read_glb(raw)['central']
    require(pos[VERTEX]==OLD and idx.count(VERTEX)==1,'exact vertex and reference count')
    require(sum(idx.count(i) for i,p in enumerate(pos) if p==NEW)==5,'shared neighboring height')
    i=idx.index(VERTEX); triangle=idx[i-i%3:i-i%3+3]; require(OTHER in [pos[j] for j in triangle],'target edge')
    old_tri=[pos[j] for j in triangle]; new_tri=[NEW if j==VERTEX else pos[j] for j in triangle]
    def edges(t): return [edge(t[j],t[(j+1)%3]) for j in range(3)]
    old_edges=edges(old_tri); new_edges=edges(new_tri); targets=set(old_edges+new_edges)
    before=Counter()
    for n in range(0,len(idx),3):
        t=[pos[j] for j in idx[n:n+3]]
        for e in edges(t):
            if e in targets: before[e]+=1
    after=before.copy(); after.subtract(old_edges); after.update(new_edges)
    require(before[edge(OTHER,OLD)]==before[edge(OTHER,NEW)]==1,'unpaired target edges')
    require(after[edge(OTHER,OLD)]==0 and after[edge(OTHER,NEW)]==2,'paired target edge')
    require(all(0<=n<=2 for n in after.values()),'no introduced nonmanifold local edge')
    require(sum(n==1 for n in after.values())<sum(n==1 for n in before.values()),'net reduction of local unpaired edges')
    length=struct.unpack_from('<I',raw,12)[0]; doc=json.loads(raw[20:20+length]); mesh=next(m for m in doc['meshes'] if m['name']=='central')
    acc=doc['accessors'][mesh['primitives'][0]['attributes']['POSITION']]; view=doc['bufferViews'][acc['bufferView']]
    off=28+length+view.get('byteOffset',0)+acc.get('byteOffset',0)+VERTEX*12+4
    require(struct.unpack_from('<f',raw,off)[0]==OLD[1],'byte offset')
    result=bytearray(raw); struct.pack_into('<f',result,off,NEW[1]); result=bytes(result)
    require(result[:off]==raw[:off] and result[off+4:]==raw[off+4:],'only target float changed')
    return result,{'vertex':VERTEX,'old_xyz':OLD,'new_xyz':NEW,'delta_m':NEW[1]-OLD[1],'changed_float_offset':off,'target_edge_count_before':[1,1],'target_edge_count_after':2,'local_unpaired_before':sum(n==1 for n in before.values()),'local_unpaired_after':sum(n==1 for n in after.values()),'source_glb_sha256':hashlib.sha256(raw).hexdigest(),'candidate_glb_sha256':hashlib.sha256(result).hexdigest(),'scope':'local exact 3D edge check only; xz/indices/materials unchanged; no claim about absolute height or native render'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('world',type=Path);p.add_argument('candidate',type=Path);p.add_argument('report',type=Path);a=p.parse_args()
    require(not a.candidate.exists() and not a.report.exists(),'output exists')
    require(sha(a.world)==SOURCES['r08_integrated_world']['asset']['sha256'],'source hash')
    with zipfile.ZipFile(a.world) as z: raw=z.read('world.glb')
    result,report=repair(raw)
    with a.candidate.open('xb') as f: f.write(result)
    require(sha(a.candidate)==report['candidate_glb_sha256'],'candidate readback')
    with a.report.open('x',encoding='utf-8',newline='\n') as f: json.dump(report,f,indent=2,sort_keys=True);f.write('\n')
    print(json.dumps(report,indent=2))
