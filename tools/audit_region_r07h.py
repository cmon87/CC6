#!/usr/bin/env python3
"""Read actual regional outputs and localize unresolved terrain; no new heights."""
import argparse, collections, json, pathlib as P, sys
import numpy as np
from scipy import ndimage
from shapely.geometry import box
from produce_region_r07h import INDEX,sha,readgz,need,write
from reconcile_region_r07g import Mesh,group_edge,horizontal,CORES,HEIGHT_LIMIT
import group_worker_r07g as w
import pilot_r07 as pilot

def audit(index_path,batch_path,out):
    need(sha(index_path)==INDEX,'index identity');idx=readgz(index_path);batch=json.loads(batch_path.read_text());root=batch_path.parent;m=json.loads((root/'manifest.json').read_text());need(batch['index_sha256']==INDEX,'batch identity');edges={};ok=set();faces=0;land=0.;buildings=set()
    for k,r in batch['groups'].items():
        if r['status']!='PASS':continue
        p=root/'groups'/k;rep=json.loads((p/'report.json').read_text());need(sha(p/'report.json')==r['report_sha256'] and all(sha(p/n)==h for n,h in rep['outputs'].items()),'group hash '+k);b=idx['jobs'][k]['bbox_rd'];ms={(k,c):Mesh(p/(c+'.glb')) for c in CORES};faces+=sum(len(v.f) for v in ms.values());land+=sum(float(np.cross(x.v[x.f][:,1]-x.v[x.f][:,0],x.v[x.f][:,2]-x.v[x.f][:,0])[:,1].astype(np.float64).sum()/2) for x in ms.values());ok.add(k)
        owned={v['id'] for v in json.loads((p/'ownership.json').read_text()) if v['id'] in idx['jobs'][k]['building_ids']};need(owned==set(idx['jobs'][k]['building_ids']) and not owned&buildings,'ownership '+k);buildings|=owned
        for side,rd in [('west',b[0]),('east',b[2]),('south',b[1]),('north',b[3])]:edges[k,side]=horizontal(group_edge(ms,k,side,rd))
    checks=[];adj=collections.defaultdict(set)
    for e in idx['shared_group_edges']:
        a,b=e['a'],e['b'];
        if a not in ok or b not in ok:continue
        sa,sb=('east','west') if e['axis']=='x' else ('north','south');va,ea=edges[a,sa];vb,eb=edges[b,sb];common=va.keys()&vb.keys();delta=[abs(va[k]-vb[k]) for k in common];topology=va.keys()==vb.keys() and ea==eb;d=max(delta,default=0);status='PASS' if topology and d==0 else 'RECONCILABLE' if topology and d<=HEIGHT_LIMIT else 'INCONCLUSIVE';checks.append({'a':a,'b':b,'axis':e['axis'],'rd':e['rd'],'topology_equal':topology,'vertices_a':len(va),'vertices_b':len(vb),'common':len(common),'max_height_delta_m':d,'status':status});
        if status in ('PASS','RECONCILABLE'):adj[a].add(b);adj[b].add(a)
    remain=set(ok);components=[]
    while remain:
        q=[min(remain)];rem=set(q)
        while q:
            u=q.pop();new=adj[u]&remain-rem;rem|=new;q.extend(sorted(new))
        remain-=rem;components.append(sorted(rem))
    missing={}
    for k,r in batch['groups'].items():
        if r['status']!='INCONCLUSIVE' or not r.get('log'):continue
        text=P.Path(r['log']).read_text()
        if 'context sensitivity gate not passed' not in text:continue
        b=tuple(idx['jobs'][k]['bbox_rd']);outer=w.expand(b,150);inputs,objs,_=w.read_inputs(m,outer);d,tr=w.raster(m,outer,'DTM');gs=lambda kind:[g for f,g in objs[kind].values() if f['properties']['relatieve_hoogteligging']==0];wm=w.mask(gs('waterdeel'),outer);bm=w.mask(gs('pand'),outer);pilot.N=d.shape[0];z,prov,dist=pilot.solve(d,wm,bm);known=np.isfinite(d)&~wm;need(np.array_equal(z[known],d[known]) and not np.isfinite(z[wm]).any(),'source invariant');ix=w.slice_for(outer,b,.5);u=~wm[ix]&~np.isfinite(z[ix]);lab,n=ndimage.label(u);landlab,_=ndimage.label(~wm);landids=np.unique(landlab[ix][u]);observed=set(np.unique(landlab[known]).tolist());isolated=np.isin(landlab[ix],list(set(landids.tolist())-observed))&u;rows=[]
        for i in range(1,n+1):
            c=lab==i;y,x=np.where(c);bounds=[b[0]+x.min()*.5,b[3]-(y.max()+1)*.5,b[0]+(x.max()+1)*.5,b[3]-y.min()*.5];g=box(*bounds);cells=int(c.sum());rows.append({'cells':cells,'bbox_rd':bounds,'under_bgt_pand_cells':int((bm[ix]&c).sum()),'isolated_no_dtm_cells':int((isolated&c).sum()),'max_distance_to_observed_m':float(dist[ix][c].max()),'intersecting_building_bbox_candidates':[i for i,(f,p) in objs['pand'].items() if p.intersects(g)]})
        missing[k]={'unresolved_cells':int(u.sum()),'under_bgt_pand_cells':int((u&bm[ix]).sum()),'isolated_no_dtm_cells':int(isolated.sum()),'components':sorted(rows,key=lambda x:-x['cells']),'status':'INCONCLUSIVE'};print(k,'unresolved',int(u.sum()),flush=True)
    result={'status':'INCONCLUSIVE','scope':'independent group readback, cross-group seam audit and unresolved cell diagnosis only','script_sha256':sha(__file__),'index_sha256':INDEX,'batch_report_sha256':sha(batch_path),'pass_groups':len(ok),'faces':faces,'land_area_m2_float32':land,'unique_owned_buildings':len(buildings),'seam_counts':dict(collections.Counter(e['status'] for e in checks)),'seams':checks,'connected_components_exact_or_reconcilable':sorted(components,key=lambda x:-len(x)),'unresolved':missing,'unresolved_cells_total':sum(x['unresolved_cells'] for x in missing.values()),'unresolved_area_m2':sum(x['unresolved_cells'] for x in missing.values())*.25,'unresolved_under_bgt_pand_cells':sum(x['under_bgt_pand_cells'] for x in missing.values()),'unresolved_isolated_no_dtm_cells':sum(x['isolated_no_dtm_cells'] for x in missing.values()),'coarse_fine_transition':'NOT_RUN','native':'NOT_RUN'};need(not out.exists(),'output conflict');write(out,result);print(json.dumps({k:v for k,v in result.items() if k not in ('seams','unresolved','connected_components_exact_or_reconcilable')},indent=2),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('index',type=P.Path);p.add_argument('batch',type=P.Path);p.add_argument('out',type=P.Path);a=p.parse_args();print('R07H: seam audit and targeted gap diagnosis',flush=True);audit(a.index,a.batch,a.out)
