"""Bounded PDOK acquisition for A/B only; raw pages and identity manifest, no geometry change."""
import argparse, concurrent.futures, hashlib, json, pathlib, urllib.parse, urllib.request, datetime, time
BASE='https://api.pdok.nl/kadaster/bgt/ogc/v1/collections/'
CRS='http://www.opengis.net/def/crs/EPSG/0/28992'
BBOX='115987,483587,117487,485087'
KINDS=('overbruggingsdeel','spoor')

def acquire(kind, out, bbox=BBOX, limit=1000, label=None):
    url=BASE+kind+'/items?'+urllib.parse.urlencode(dict(bbox=bbox,**{'bbox-crs':CRS,'crs':CRS,'limit':limit}))
    pages=[]; seen=set(); ids=set(); count=0
    for page in range(1,41):
        if url in seen or not url.startswith(BASE+kind+'/items?'): raise ValueError('bad or repeated next URL')
        seen.add(url)
        for attempt in range(2):
            try:
                with urllib.request.urlopen(urllib.request.Request(url,headers={'Accept':'application/geo+json'}),timeout=30) as f:
                    raw=f.read(12_000_001); crs=f.headers.get('Content-Crs'); final=f.geturl()
                break
            except Exception:
                if attempt: raise
                time.sleep(1)
        if len(raw)>12_000_000: raise ValueError('page byte limit')
        obj=json.loads(raw); features=obj['features']; assert obj['type']=='FeatureCollection' and obj['numberReturned']==len(features) and features is not None
        if crs and '28992' not in crs: raise ValueError('RD content CRS mismatch '+crs)
        for f in features:
            p=f['properties']; key=(p['lokaal_id'],p['version']); assert key not in ids, key; ids.add(key)
            coords=f['geometry']['coordinates']; stack=[coords]; points=0; intersects=False; xs=[];ys=[]
            while stack:
                a=stack.pop()
                if isinstance(a,list) and a and isinstance(a[0],(int,float)):
                    assert 110000<a[0]<125000 and 475000<a[1]<495000, a;points+=1;xs.append(a[0]);ys.append(a[1])
                else: stack.extend(a)
            x0,y0,x1,y1=map(float,bbox.split(',')); assert points and min(xs)<=x1 and max(xs)>=x0 and min(ys)<=y1 and max(ys)>=y0, key
        name=f'{label or kind}_{page:02}.json'; (out/name).write_bytes(raw); count+=len(features)
        links=[a['href'] for a in obj['links'] if a['rel']=='next']; assert len(links)<=1
        pages.append(dict(file=name,url=final,content_crs=crs,sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),records=len(features),timestamp=obj.get('timeStamp'),numberMatched=obj.get('numberMatched')))
        print(kind,page,len(features),flush=True)
        if not links: return dict(kind=kind,records=count,pages=pages,coverage='INCONCLUSIVE' if any(a['numberMatched'] is None for a in pages) else 'pagination complete; physical completeness not asserted')
        url=links[0]
    raise ValueError('page limit')

OFFSET_AREAS={'bridgepath':'116388,484430,116400,484442','locals':'116388,484405,116411,484417','path_south':'116495,483792,116506,483804','abri':'117095,484996,117108,485008'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=pathlib.Path);p.add_argument('--offsets',action='store_true',help='Only eight small road queries for the five existing offsets');a=p.parse_args();a.output.mkdir(exist_ok=False)
    if a.offsets:
        tasks=[(kind,area,bbox) for area,bbox in OFFSET_AREAS.items() for kind in ('wegdeel','ondersteunendwegdeel')]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex: results=list(ex.map(lambda t:acquire(t[0],a.output,t[2],100,t[1]+'_'+t[0]),tasks))
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex: results=list(ex.map(lambda k:acquire(k,a.output),KINDS))
    m=dict(schema='cc6.infrastructure.source.r09b/1',utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),bbox_rd=list(map(int,BBOX.split(','))),crs=CRS,results=results,scope='Raw BGT snapshot A/B bbox intersection; current object status and independent completeness separate; no elevation measurements.')
    (a.output/'manifest.json').write_text(json.dumps(m,indent=2)+'\n');print('Acquisition PASS',sum(a['records'] for a in results),flush=True)
if __name__=='__main__':main()
