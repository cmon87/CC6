#!/usr/bin/env python3
"""Read-only regional job and full footprint ownership index. No solver or source acquisition."""
import argparse, collections, gzip, hashlib, json, math, pathlib, platform, sys, time, zipfile
import shapely
from shapely.geometry import box, shape
BBOX=(113000,481000,120000,488000)
ORIGIN=(116736.927,484336.787)
BASE='0b06a38c2cfe723ce5931a40ac39d94e50f3e5c3'
AUDIT_SHA='28957ddb2c318b64e636d4ca2e98c39cc159fe59cd5ddaa68b31fc54b9624d06'
REFERENCE_SHA='60f7186c8b8a4509211a8902c460f5f0788a3c2768f035adb39aa276ba582238'
REPORT_SHA='4fdc9bade1d02b5aa33fce828301e9957d2316fa4c57802f9c3764f799eab2c4'
HALOS=(60,100,150)
KINDS=('pand','waterdeel')
def require(ok,msg):
    if not ok: raise ValueError(msg)
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def sha(data):return hashlib.sha256(data).hexdigest()
def file_sha(path):return sha(path.read_bytes())
def key(x,y):return f'{x}_{y}'
def active(p):return p['eind_registratie'] is None and p['termination_date'] is None and p['status']=='bestaand' and p['plus_status'] in (None,'bestaand')
def owner(g,step=100):
    p=g.representative_point();return (math.floor(p.x/step)*step,math.floor(p.y/step)*step)
def bounds(x,y,size):return (x,y,x+size,y+size)
def expand(b,h):return (b[0]-h,b[1]-h,b[2]+h,b[3]+h)
def inside(b,outer=BBOX):return outer[0]<=b[0]<=b[2]<=outer[2] and outer[1]<=b[1]<=b[3]<=outer[3]
def coverage_tiles(b):
    # Positive-area intersection, not merely touching an edge. Geometry still retrieved whole.
    return sorted(key(x,y) for x in range(BBOX[0],BBOX[2],1000) for y in range(BBOX[1],BBOX[3],1000)
        if max(x,b[0])<min(x+1000,b[2]) and max(y,b[1])<min(y+1000,b[3]))
def jobs():
    out={}
    for x in range(BBOX[0],BBOX[2],200):
        for y in range(BBOX[1],BBOX[3],200):
            b=bounds(x,y,200);k=key(x,y)
            out[k]={'bbox_rd':b,'children_100m':[key(x+i,y+j) for i in (0,100) for j in (0,100)],
                'distance_to_radion_m':box(*b).distance(shapely.Point(*ORIGIN)),
                'contexts':{str(h):{'bbox_rd':expand(b,h),'source_tiles':coverage_tiles(expand(b,h)),
                                      'inside_region':inside(expand(b,h))} for h in HALOS},
                'building_ids':[],'state':'NOT_RUN' if inside(expand(b,max(HALOS))) else 'DEFERRED_OUTER_CONTEXT'}
    return out

def run(root,report_path,audit_path,reference_path,out):
    start=time.monotonic();require(not out.exists(),'Output path already exists')
    require(file_sha(report_path)==REPORT_SHA and file_sha(audit_path)==AUDIT_SHA and file_sha(reference_path)==REFERENCE_SHA,'Accepted proof identity mismatch')
    with zipfile.ZipFile(audit_path) as z:audit=json.loads(z.read('CC6_BGT_AUDIT_R07.json'))
    with zipfile.ZipFile(reference_path) as z:reference=json.loads(z.read('SUMMARY.json'))
    require(audit['bbox_rd']==reference['bbox_rd']==list(BBOX) and audit['source_report_sha256']==REPORT_SHA and reference['previous_audit_sha256']==AUDIT_SHA and reference['status']['source_coverage']=='PASS','Scope mismatch')
    report=json.loads(gzip.decompress(report_path.read_bytes()));require(report['bbox_rd']==list(BBOX) and report['status']==report['backup']=='PASS','R06 receipt')
    expected={r['sha256']:r for r in report['layers'] if r['kind'] in KINDS};require(len(expected)==98,'98 verified BGT layers required')
    found={};objects={k:{} for k in KINDS};occurrences=collections.Counter();dups=collections.Counter()
    print('R07 regional index: reuse accepted sources; no downloads or height reconstruction.',flush=True)
    for p in sorted(root.rglob('*.gz')):
        raw=p.read_bytes();h=sha(raw);require(h in expected,'Unexpected payload: '+str(p));require(h not in found,'Duplicate physical payload: '+str(p));found[h]=True
        r=expected[h];d=json.loads(gzip.decompress(raw));kind=r['kind'];tile=r['tile']
        require(d['bbox_rd']==r['bbox_rd'] and d['kind']==kind and len(raw)==r['bytes'],'Receipt identity mismatch')
        for f in d['features']:
            props=f['properties']
            if not active(props):continue
            ident=props['lokaal_id'];occurrences[kind]+=1
            if ident in objects[kind]:
                old=objects[kind][ident];require(old['version']==props['version'] and old['fingerprint']==sha(canonical(f)),'Conflicting current record: '+ident);old['source_tiles'].append(tile);dups[kind]+=1;continue
            g=shape(f['geometry']);require(not g.is_empty and g.is_valid,'Accepted geometry invalid: '+ident)
            obj={'id':ident,'version':props['version'],'relative_level':props['relatieve_hoogteligging'],'fingerprint':sha(canonical(f)),'bbox_rd':g.bounds,'source_tiles':[tile]}
            if kind=='pand':
                obj['owner_100m_rd']=owner(g);obj['group_200m_rd']=owner(g,200)
                obj['fully_inside_region']=inside(g.bounds)
            objects[kind][ident]=obj
        if len(found)%14==0:print(f'Indexed {len(found)}/98 verified payloads',flush=True)
    require(set(found)==set(expected),'Missing source payloads')
    for k in KINDS:
        require(set(objects[k])==set(audit['active_ids'][k]) and len(objects[k])==reference['kinds'][k]['matched_ids'],'Accepted current ID set mismatch: '+k)
    blocks=jobs();outside=[];extent_deferred=[];cross100=0;cross200=0;edge=[];halo_hist=collections.Counter();maxdim=0
    for ident,b in sorted(objects['pand'].items()):
        x,y=b['owner_100m_rd'];u,v=b['group_200m_rd'];k=key(u,v);bb=b['bbox_rd'];maxdim=max(maxdim,bb[2]-bb[0],bb[3]-bb[1]);b['source_tiles'].sort()
        cross100+=not inside(bb,bounds(x,y,100));cross200+=not inside(bb,bounds(u,v,200))
        if not b['fully_inside_region']:edge.append(ident)
        if k not in blocks:outside.append(ident);b['disposition']='DEFERRED_OWNER_OUTSIDE';continue
        blocks[k]['building_ids'].append(ident)
        h=next((h for h in HALOS if inside(bb,expand(bounds(u,v,200),h))),None)
        b['footprint_min_context_m']=h
        if h is None:extent_deferred.append(ident);b['disposition']='DEFERRED_EXTENT_GT_150M'
        elif not b['fully_inside_region']:b['disposition']='DEFERRED_REGION_EDGE';halo_hist[str(h)]+=1
        else:b['disposition']='INDEXED';halo_hist[str(h)]+=1
    assigned=[i for v in blocks.values() for i in v['building_ids']];require(len(assigned)==len(set(assigned)) and set(assigned).isdisjoint(outside) and set(assigned)|set(outside)==set(objects['pand']),'Ownership accounting')
    for b in objects['waterdeel'].values():b['source_tiles'].sort() # water is clipped per mesh, never assigned a single building owner
    pairs=[]
    for k,b in sorted(blocks.items()):
        x,y=b['bbox_rd'][:2]
        for dx,dy in ((200,0),(0,200)):
            n=key(x+dx,y+dy)
            if n in blocks:pairs.append({'a':k,'b':n,'axis':'x' if dx else 'y','rd':x+200 if dx else y+200,'state':'NOT_RUN'})
    require(len(blocks)==1225 and len(pairs)==2380,'Regional grid mismatch')
    priority=sorted(blocks,key=lambda k:(blocks[k]['distance_to_radion_m'],k))
    # No final route/LOD policy inferred from this distance ordering.
    data={'schema':1,'base_ref':BASE,'bbox_rd':BBOX,'origin_rd':ORIGIN,'scope':'Regional source/job index only; no height, water level, seam or production acceptance','jobs':blocks,'priority_radion_distance_only':priority,'shared_group_edges':pairs,'buildings':objects['pand'],'water_reference_only':objects['waterdeel'],'owner_outside':outside}
    out.mkdir(parents=True,exist_ok=False)
    index=out/'regional_index.json.gz';index.write_bytes(gzip.compress(canonical(data),mtime=0))
    read=json.loads(gzip.decompress(index.read_bytes()));require(len(read['buildings'])==len(objects['pand']) and len(read['shared_group_edges'])==len(pairs) and read['owner_outside']==outside,'Output readback')
    summary={'schema':1,'stage':'R07 regional ownership and job index','status':'PASS','base_ref':BASE,'script_sha256':file_sha(pathlib.Path(__file__)),'environment':{'python':platform.python_version(),'shapely':shapely.__version__,'geos':shapely.geos_version_string},'inputs':{'r06_report':REPORT_SHA,'audit':AUDIT_SHA,'independent_reference':REFERENCE_SHA},'bbox_rd':BBOX,'counts':{'payloads':len(found),'building_objects':len(objects['pand']),'water_reference_objects':len(objects['waterdeel']),'building_occurrences':occurrences['pand'],'building_duplicates':dups['pand'],'groups':len(blocks),'blocks_100m':sum(len(v['children_100m']) for v in blocks.values()),'cross_group_edges':len(pairs),'assigned_once':len(assigned),'owner_outside':len(outside),'cross_owner_100m_bbox':cross100,'cross_group_200m_bbox':cross200,'footprint_cross_region':len(edge),'footprint_exceeds_150m_context':len(extent_deferred),'edge_context_deferred_groups':sum(b['state']!='NOT_RUN' for b in blocks.values()),'footprint_context_min_histogram':dict(halo_hist)},'max_footprint_bbox_span_m':maxdim,'top_priority_groups':priority[:10],'index_sha256':file_sha(index),'index_bytes':index.stat().st_size,'elapsed_s':time.monotonic()-start,'criteria':{'accepted_id_sets':'PASS','exactly_once_or_explicit_owner_outside':'PASS','full_footprint_bbox_retained':'PASS','index_readback':'PASS','group_execution':'NOT_RUN','edge_reconciliation':'NOT_RUN','native':'NOT_RUN'}}
    (out/'report.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,required=True);p.add_argument('--report',type=pathlib.Path,required=True);p.add_argument('--audit',type=pathlib.Path,required=True);p.add_argument('--reference',type=pathlib.Path,required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args();run(a.root,a.report,a.audit,a.reference,a.out)
if __name__=='__main__':main()
