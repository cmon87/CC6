#!/usr/bin/env python3
"""Independent overlap diagnostic, on the verified R06 objects only. No repair."""
import argparse, gzip, hashlib, json, pathlib, sys, platform
import numpy as np
import shapely as s
from shapely.geometry import shape, box
from shapely.strtree import STRtree

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=pathlib.Path);p.add_argument('audit',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);a=p.parse_args()
    proof=json.loads(a.audit.read_text()); assert all(proof['status'][k]=='PASS' for k in ('integrity','current_identity','individual_geometry','boundary_coverage'))
    expected={(x['tile'],x['kind']):x['sha256'] for x in proof['layer_results']}; seen=set(); records={}; region=box(*proof['bbox_rd'])
    for path in sorted(a.root.rglob('*.gz')):
        raw=path.read_bytes(); d=json.loads(gzip.decompress(raw)); k=d['kind']; t='_'.join(map(str,d['bbox_rd'][:2])); key=t,k
        if key in seen or hashlib.sha256(raw).hexdigest()!=expected[key]: raise ValueError('input mismatch')
        seen.add(key); ids=set(d['active_ids'])
        for f in d['features']:
            q=f['properties']; ident=q['lokaal_id']; v=(k,ident)
            if ident not in ids or not(q['eind_registratie'] is None and q['termination_date'] is None and q['status']=='bestaand' and q['plus_status'] in (None,'bestaand')) or v in records: continue
            records[v]=(shape(f['geometry']),q['relatieve_hoogteligging'],q['version'])
    if seen!=set(expected): raise ValueError('missing input')
    keys=list(records); assert len(keys)==sum(x['unique_active_ids'] for x in proof['summary'].values())
    g=np.array([records[k][0] for k in keys],dtype=object); levels=np.array([records[k][1] for k in keys],dtype=object); kinds=np.array([k[0] for k in keys]); tree=STRtree(g)
    results=[]; totals={}; tested=0; unknown=[]
    for i in np.flatnonzero([x is None for x in levels]): unknown.append(keys[i])
    for start in range(0,len(g),512):
        i,j=tree.query(g[start:start+512],predicate='intersects'); i=i+start; mask=(i<j); i=i[mask];j=j[mask];tested+=len(i)
        for begin in range(0,len(i),512):
            ii=i[begin:begin+512];jj=j[begin:begin+512]
            areas=s.area(s.intersection(s.intersection(g[ii],g[jj]),region))
            for x,y,z in zip(ii,jj,areas):
                if not z>0: continue
                category='/'.join(sorted((kinds[x],kinds[y]))); level='unknown' if levels[x] is None or levels[y] is None else ('equal' if levels[x]==levels[y] else 'different')
                stat=totals.setdefault(category+'/'+level,{'positive_area_pairs':0,'gt_0_01m2_pairs':0,'max_area_m2':0.,'sum_pair_area_m2':0.});stat['positive_area_pairs']+=1;stat['gt_0_01m2_pairs']+=int(z>0.01);stat['max_area_m2']=max(stat['max_area_m2'],float(z));stat['sum_pair_area_m2']+=float(z)
                if z>0.01: results.append({'a':keys[x],'b':keys[y],'versions':[records[keys[x]][2],records[keys[y]][2]],'levels':[levels[x],levels[y]],'area_m2':float(z)})
    result={'schema':1,'stage':'bgt-inter-object-topology-r07','base_ref':proof['base_ref'],'audit_sha256':hashlib.sha256(a.audit.read_bytes()).hexdigest(),'script_sha256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),'environment':{'python':sys.version,'platform':platform.platform(),'shapely':s.__version__,'geos':s.geos_version_string,'numpy':np.__version__},'bbox_rd':proof['bbox_rd'],'object_count':len(g),'intersecting_pairs_tested':tested,'unknown_level_ids':unknown,'threshold_m2':0.01,'totals':totals,'overlaps_gt_threshold':results,'status':'INCONCLUSIVE' if unknown or any(k.endswith('/equal') and v['gt_0_01m2_pairs'] for k,v in totals.items()) else 'PASS','scope':'positive area overlaps clipped to region; threshold diagnostic only, pair sums not union area; no topology repair, no full BGT surface coverage claim'}
    with a.output.open('x') as f:json.dump(result,f,ensure_ascii=False,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in result.items() if k not in ('overlaps_gt_threshold','unknown_level_ids')},indent=2)); print('unknown levels',len(unknown),'overlaps',len(results))
if __name__=='__main__': main()
