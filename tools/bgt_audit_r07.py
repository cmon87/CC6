#!/usr/bin/env python3
"""Read-only CC6 R06 audit; requires Shapely 2. No source download or repair."""
import argparse, collections, gzip, hashlib, json, pathlib, platform, sys
import shapely
from shapely.geometry import shape, box
from shapely.strtree import STRtree
from shapely.validation import explain_validity
KINDS=('pand','waterdeel')
RD='http://www.opengis.net/def/crs/EPSG/0/28992'
BASE='https://api.pdok.nl/kadaster/bgt/ogc/v1/collections/'
def canonical(x): return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def sha(x): return hashlib.sha256(x).hexdigest()
def active(f):
    p=f['properties']; return p['eind_registratie'] is None and p['termination_date'] is None and p['status']=='bestaand' and p['plus_status'] in (None,'bestaand')
def require(ok,message):
    if not ok: raise ValueError(message)
def audit(root,report_path):
    rb=report_path.read_bytes(); report=json.loads(gzip.decompress(rb)); bbox=report['bbox_rd']
    tiles={f'{x}_{y}':box(x,y,x+1000,y+1000) for x in range(bbox[0],bbox[2],1000) for y in range(bbox[1],bbox[3],1000)}
    entries=[r for r in report['layers'] if r['kind'] in KINDS]; expected={(r['tile'],r['kind']):r for r in entries}
    require(len(entries)==len(expected)==len(tiles)*2 and set(expected)=={(t,k) for t in tiles for k in KINDS},'inventory')
    require(report['status']=='PASS' and report['backup']=='PASS','source report')
    records={}; seen=set(); failures=[]; invalid=[]; off_tile=[]; duplicate_versions=[]; version_conflicts=[]; missing_tiles=[]; touch_missing=[]; current_conflicts=[]; rows=[]; counts=collections.Counter(); by_active=collections.defaultdict(set)
    tile_tree=STRtree(list(tiles.values())); tile_keys=list(tiles)
    for path in sorted(root.rglob('*.gz')):
        raw=path.read_bytes()
        try:
            d=json.loads(gzip.decompress(raw)); k=d['kind']; t='_'.join(map(str,d['bbox_rd'][:2])); key=(t,k)
            require(key in expected and key not in seen,'unexpected/duplicate layer '+str(key)); r=expected[key]
            require(d['schema']==r['schema']==1 and d['bbox_rd']==r['bbox_rd'] and tuple(tiles[t].bounds)==tuple(d['bbox_rd']),'bbox/schema')
            require(sha(raw)==r['sha256'] and len(raw)==r['bytes'] and hashlib.md5(raw).hexdigest()==r['md5'],'payload hash/size')
            require(d['source']==r['source']==BASE+k+'/items' and d['requested_crs']==RD,'source/CRS')
            fs=d['features']; require(len(fs)==d['count']==r['count'] and sha(canonical(fs))==r['features_sha256'],'feature count/hash')
            pos=0; urls=set(); missing_crs=0
            for page in d['pages']:
                n=page['returned']; url=page['url']; require(type(n) is int and n>=0 and url not in urls and url.split('?')[0]==d['source'],'page metadata')
                require(pos+n<=len(fs) and sha(canonical(fs[pos:pos+n]))==page['features_sha256'],'page hash')
                crs=page.get('content_crs'); require(not crs or crs.strip('<> ')==RD,'page CRS'); missing_crs+=not bool(crs)
                urls.add(url); pos+=n
            require(pos==len(fs) and len(d['pages'])==r['pages'],'page count')
            aids=[f['properties']['lokaal_id'] for f in fs if active(f)]
            require(aids==d['active_ids'] and len(aids)==len(set(aids))==d['current']==r['current'],'current selection')
            fingerprints=set()
            for f in fs:
                h=sha(canonical(f)); require(h not in fingerprints,'duplicate raw record'); fingerprints.add(h)
                p=f['properties']; ident=p['lokaal_id']; ver=p['version']; require(isinstance(ident,str) and ident and isinstance(ver,str) and ver,'missing ID/version')
                v=(k,ident,ver); a=active(f); counts[k,'raw']+=1; counts[k,'active']+=a
                if v not in records:
                    g=shape(f['geometry']); valid=g.geom_type in ('Polygon','MultiPolygon') and not g.is_empty and g.is_valid and g.area>0
                    b=g.bounds; valid=valid and len(b)==4 and 0<=b[0]<=b[2]<=300000 and 280000<=b[1]<=b[3]<=630000
                    if not valid: invalid.append({'key':v,'active':a,'reason':explain_validity(g),'tile':t})
                    records[v]={'hash':h,'geometry':g,'valid':valid,'active':a,'tiles':{t},'level':p.get('relatieve_hoogteligging')}
                else:
                    z=records[v]; duplicate_versions.append(v)
                    if h!=z['hash']: version_conflicts.append({'key':v,'tile':t,'original_tiles':sorted(z['tiles']),'hashes':[z['hash'],h]})
                    z['tiles'].add(t)
                z=records[v]
                if z['valid'] and not z['geometry'].intersects(tiles[t]): off_tile.append({'key':v,'tile':t})
                if a: by_active[k,ident].add(ver)
            seen.add(key); rows.append({'tile':t,'kind':k,'raw':len(fs),'current':len(aids),'pages':len(d['pages']),'missing_page_crs':missing_crs,'sha256':r['sha256'],'status':'PASS'})
        except Exception as e: failures.append({'file':str(path),'error':str(e)})
        print(f'{len(rows)}/{len(expected)} verified; {len(failures)} errors',flush=True)
    for (k,ident),versions in by_active.items():
        if len(versions)>1: current_conflicts.append({'kind':k,'id':ident,'versions':sorted(versions)})
    for v,z in records.items():
        if not z['valid']: continue
        g=z['geometry']
        for i in tile_tree.query(g,predicate='intersects'):
            t=tile_keys[i]
            if t not in z['tiles'] and (t,v[0]) in seen:
                item={'key':v,'tile':t,'active':z['active']}
                if g.intersection(tiles[t]).area>0: missing_tiles.append(item)
                else: touch_missing.append(item)
    summary={k:{'raw_records':counts[k,'raw'],'active_records':counts[k,'active'],'unique_versions':sum(v[0]==k for v in records),'unique_active_versions':sum(v[0]==k and z['active'] for v,z in records.items()),'unique_active_ids':sum(a[0]==k for a in by_active),'duplicate_version_occurrences':sum(v[0]==k for v in duplicate_versions),'active_duplicate_occurrences':counts[k,'active']-sum(v[0]==k and z['active'] for v,z in records.items())} for k in KINDS}
    issues={'layer_errors':failures,'missing_layers':sorted(set(expected)-seen),'invalid_geometry':invalid,'outside_tile':off_tile,'same_version_content_conflicts':version_conflicts,'multiple_current_versions':current_conflicts,'positive_area_missing_tile':missing_tiles,'boundary_touch_missing_tile':touch_missing}
    return {'schema':1,'stage':'bgt-audit-r07','base_ref':'57867b35b121250ce9319833e6ae8213773f18d4','script_sha256':sha(pathlib.Path(__file__).read_bytes()),'source_report_sha256':sha(rb),'environment':{'python':sys.version,'platform':platform.platform(),'shapely':shapely.__version__,'geos':shapely.geos_version_string},'bbox_rd':bbox,'verified_layers':len(seen),'expected_layers':len(expected),'layer_results':rows,'summary':summary,'issues':issues,'active_ids':{k:sorted(v[1] for v in by_active if v[0]==k) for k in KINDS},'status':{'integrity':'PASS' if seen==set(expected) and not failures else 'INCONCLUSIVE','current_identity':'PASS' if seen==set(expected) and not(version_conflicts or current_conflicts or failures) else 'INCONCLUSIVE','individual_geometry':'PASS' if seen==set(expected) and not(invalid or off_tile or failures) else 'INCONCLUSIVE','boundary_coverage':'PASS' if seen==set(expected) and not(missing_tiles or failures or invalid or version_conflicts) else 'INCONCLUSIVE','inter_object_topology':'NOT_RUN','source_coverage':'INCONCLUSIVE'}}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=pathlib.Path);p.add_argument('source_report',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);a=p.parse_args(); result=audit(a.root,a.source_report)
    with a.output.open('x') as f: json.dump(result,f,ensure_ascii=False,indent=2,allow_nan=False)
    print(json.dumps({'summary':result['summary'],'status':result['status'],'issue_counts':{k:len(v) for k,v in result['issues'].items()},'output':str(a.output)},indent=2),flush=True)
if __name__=='__main__': main()
