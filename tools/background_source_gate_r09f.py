"""Read-only local preflight of five existing source files for the C fixture."""
import argparse, gzip, hashlib, json, math, shutil, subprocess, re
from pathlib import Path

def sha256(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()

def active(p):
    return p['eind_registratie'] is None and p['termination_date'] is None and p['status']=='bestaand' and p['plus_status'] in (None,'bestaand')

def coords(x):
    if isinstance(x,list):
        if len(x)>=2 and isinstance(x[0],(int,float)) and isinstance(x[1],(int,float)): yield x[:2]
        else:
            for a in x: yield from coords(a)

def pand_probe(p,box):
    obj=json.load(gzip.open(p,'rt'))
    current=[];hit=[];contained=[];invalid=[]
    for f in obj['features']:
        prop=f['properties']
        if not active(prop):continue
        key=prop['lokaal_id'];current.append(key)
        xy=list(coords(f['geometry']['coordinates']))
        if not xy or not all(math.isfinite(a) for pt in xy for a in pt):
            invalid.append(key);continue
        x0=min(t[0] for t in xy);x1=max(t[0] for t in xy)
        y0=min(t[1] for t in xy);y1=max(t[1] for t in xy)
        if x0<box[2] and x1>box[0] and y0<box[3] and y1>box[1]:
            hit.append(key)
            if x0>=box[0] and x1<=box[2] and y0>=box[1] and y1<=box[3]:contained.append(key)
    valid=set(current)==set(obj['active_ids']) and not invalid and len(hit)==len(set(hit))
    return {'status':'PASS' if valid else 'INCONCLUSIVE','active_ids_total_tile':len(set(current)),
            'active_predicate_matches_register':set(current)==set(obj['active_ids']),
            'bbox_intersect_unique':len(set(hit)),'bbox_fully_inside_unique':len(set(contained)),
            'bbox_boundary_unique':len(set(hit)-set(contained)),'invalid_coordinate_records':len(invalid),
            'duplicate_hits':len(hit)-len(set(hit)),'scope':'bbox broad phase, not topology'}

def raster_probe(p,item):
    gdal=shutil.which('gdalinfo')
    if not gdal:return {'status':'NOT_RUN','reason':'gdalinfo unavailable'}
    result=subprocess.run([gdal,'-json',str(p)],capture_output=True,text=True,timeout=60,check=True)
    d=json.loads(result.stdout)
    wkt=d.get('coordinateSystem',{}).get('wkt','')
    gt=d.get('geoTransform')
    x,y=map(int,item['tile'].split('_'))
    pixel=1.0 if item['kind']=='RGB' else .5
    size=[round(1000/pixel)]*2
    expected_gt=[x,pixel,0,y+1000,0,-pixel]
    epsg_ok=bool(re.search(r'(?:ID|AUTHORITY)\s*\[\s*"EPSG"\s*,\s*"?28992"?\s*\]',wkt))
    checks={'epsg_28992':epsg_ok,'size':d.get('size')==size,
            'geoTransform':bool(gt and len(gt)==6 and all(abs(a-b)<1e-6 for a,b in zip(gt,expected_gt))),
            'bands':len(d.get('bands',[]))==(3 if item['kind']=='RGB' else 2)}
    return {'status':'PASS' if all(checks.values()) else 'INCONCLUSIVE','checks':checks,
            'size':d.get('size'),'geoTransform':gt,'coordinateSystem':d.get('coordinateSystem'),
            'bands':[{'type':b.get('type'),'noDataValue':b.get('noDataValue')} for b in d.get('bands',[])],
            'scope':'metadata only; masks, NAP and pixel-level coverage NOT_RUN'}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,default=Path('/storage/emulated/0/Documents/CC6'))
    parser.add_argument('--manifest',type=Path,default=Path(__file__).resolve().parents[1]/'config/background_fixture_r09f.json')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    c=json.loads(args.manifest.read_text())
    root=args.root.resolve()
    result={'scope':'read-only local source bytes and metadata, not asset production','root':str(root),
            'manifest_sha256':sha256(args.manifest),'checks':[]}
    for item in c['required_inputs']:
        p=root/item['local_path'];row={'kind':item['kind'],'path':str(p)}
        try:
            if not p.is_file():row.update(status='INCONCLUSIVE',reason='missing local source')
            else:
                size=p.stat().st_size;digest=sha256(p)
                row.update(bytes=size,sha256=digest)
                if size!=item['size'] or digest!=item['sha256']:row.update(status='INCONCLUSIVE',reason='source bytes/hash mismatch')
                else:
                    row['status']='PASS'
                    if item['kind']=='pand':row['detail']=pand_probe(p,c['bbox_rd'])
                    elif p.suffix=='.tif':row['detail']=raster_probe(p,item)
                    else:
                        q=json.load(gzip.open(p,'rt'));row['detail']={'status':'PASS' if q.get('kind')=='waterdeel' else 'INCONCLUSIVE','scope':'JSON structure only'}
        except Exception as e:row.update(status='INCONCLUSIVE',reason=str(e))
        result['checks'].append(row)
    result['source_bytes']='PASS' if all(x['status']=='PASS' for x in result['checks']) else 'INCONCLUSIVE'
    result['metadata_probe']='PASS' if result['source_bytes']=='PASS' and all(x.get('detail',{}).get('status')=='PASS' for x in result['checks']) else 'INCONCLUSIVE'
    result['height_masks_topology']='NOT_RUN'
    result['production']='NOT_RUN'
    out=json.dumps(result,indent=2,ensure_ascii=False)+'\n'
    if args.output:
        # Never overwrite existing evidence.
        with args.output.open('x') as f:f.write(out)
    print(out,end='')
    return 0 if result['source_bytes']=='PASS' and result['metadata_probe']=='PASS' else 2
if __name__=='__main__':raise SystemExit(main())
