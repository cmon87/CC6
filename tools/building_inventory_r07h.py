#!/usr/bin/env python3
"""Export exact BGT footprints and direct BAG references for future model placement.
No architecture guess, no fake elevation, no change to geographic geometry.
"""
import argparse, collections, gzip, hashlib, json, pathlib as P, re, sys
import shapely
from shapely.geometry import box, shape
from produce_region_r07h import INDEX,R06,sha,readgz,need,write,overlap
ORIGIN=(116736.927,484336.787)
ZONE=(ORIGIN[0]-500,ORIGIN[1]-500,ORIGIN[0]+500,ORIGIN[1]+500)

def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def fp(x):return hashlib.sha256(canonical(x)).hexdigest()
def active(p):return p['eind_registratie'] is None and p['termination_date'] is None and p['status']=='bestaand' and p['plus_status'] in (None,'bestaand')
def run(index_path,r06_path,manifest,out,bbox):
    need(sha(index_path)==INDEX and sha(r06_path)==R06,'source identity');index=readgz(index_path);need(index['origin_rd']==list(ORIGIN),'origin');r06=readgz(r06_path);rows={(r['tile'],r['kind']):r for r in r06['layers']};m=json.loads(manifest.read_text());region=box(*bbox)
    expected={i:r for i,r in index['buildings'].items() if overlap(r['bbox_rd'],bbox)};tiles=sorted({t for r in expected.values() for t in r['source_tiles'] if overlap(tuple(map(int,t.split('_')))+tuple(x+1000 for x in map(int,t.split('_'))),bbox)})
    seen={};duplicates=0
    for t in tiles:
        p=P.Path(m['tiles'][t]['pand']);need(sha(p)==rows[t,'pand']['sha256'],'source hash '+t);d=readgz(p);need(d['kind']=='pand' and d['bbox_rd']==rows[t,'pand']['bbox_rd'],'tile metadata')
        for f in d['features']:
            props=f['properties'];i=props['lokaal_id']
            if i not in expected or not active(props):continue
            q=expected[i];need(fp(f)==q['fingerprint'] and props['version']==q['version'],'object fingerprint '+i)
            if i in seen:duplicates+=1;continue
            seen[i]=f
    need(set(seen)==set(expected),'not all bbox candidates found');features=[];bag_counts=collections.Counter();excluded=[];disposition=collections.Counter()
    for i,f in sorted(seen.items()):
        g=shape(f['geometry']);need(g.is_valid and not g.is_empty,'geometry '+i)
        if g.intersection(region).area<=0:excluded.append(i);continue
        q=expected[i];p=g.representative_point();raw=f['properties'].get('bag_pnd');bag=raw if isinstance(raw,str) and re.fullmatch(r'\d{16}',raw) else None
        if bag:bag_counts[bag]+=1
        disposition[q['disposition']]+=1
        # Keep BGT footprint, not its bbox or a replacement rectangular model.
        features.append({'type':'Feature','id':i,'geometry':f['geometry'],'properties':{'bgt_id':i,'bgt_version':q['version'],'source_fingerprint':q['fingerprint'],'source_tiles':q['source_tiles'],'relative_level':q['relative_level'],'owner_100m_rd':q['owner_100m_rd'],'group_200m_rd':q['group_200m_rd'],'disposition':q['disposition'],'bag_pand_id_registered_by_bgt':bag,'bag_raw':raw,'bag_verification':'NOT_RUN','footprint_area_m2':g.area,'bbox_rd':list(g.bounds),'anchor_rd':[p.x,p.y],'anchor_local_xz_m':[p.x-ORIGIN[0],ORIGIN[1]-p.y],'anchor_y_m':None,'ground_height_status':'NOT_RUN','height_m':None,'building_year':None,'usage':None,'roof_type':None,'family':None,'model_id':None,'classification_status':'NOT_RUN'}})
    out.mkdir(parents=True,exist_ok=False);data={'schema':'cc6.building_placement/1','crs':'EPSG:28992','origin_rd':ORIGIN,'axes':'local X=east, Y=height, Z=south; metre','bbox_rd':bbox,'type':'FeatureCollection','features':features,'scope':'full BGT outlines intersecting zone; direct registered BAG references not independently verified; no inferred heights or architecture categories'}
    target=out/'building_placement_rd.json.gz';target.write_bytes(gzip.compress(canonical(data),mtime=0));read=readgz(target);need(len(read['features'])==len(features) and len({f['id'] for f in read['features']})==len(features),'inventory readback')
    report={'status':'PASS','scope':'exact zone footprint and direct BAG reference export only','script_sha256':sha(__file__),'index_sha256':INDEX,'r06_sha256':R06,'bbox_rd':bbox,'tiles':tiles,'bbox_candidates':len(expected),'excluded_no_positive_intersection':len(excluded),'footprints':len(features),'duplicate_source_records':duplicates,'valid_bag_reference_records':sum(bag_counts.values()),'unique_bag_references':len(bag_counts),'missing_or_invalid_bag_reference_records':len(features)-sum(bag_counts.values()),'bag_references_with_multiple_bgt_footprints':sum(n>1 for n in bag_counts.values()),'dispositions':dict(disposition),'inventory_sha256':sha(target),'bag_join':'NOT_RUN','3dbag_join':'NOT_RUN','height_placement':'NOT_RUN','architecture':'NOT_RUN','native':'NOT_RUN'};write(out/'report.json',report);print(json.dumps(report,indent=2),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--index',type=P.Path,required=True);p.add_argument('--r06-report',type=P.Path,required=True);p.add_argument('--manifest',type=P.Path,required=True);p.add_argument('--out',type=P.Path,required=True);p.add_argument('--bbox',type=float,nargs=4,default=ZONE);a=p.parse_args();print('R07H: exact building footprint inventory',flush=True);run(a.index,a.r06_report,a.manifest,a.out,a.bbox)
