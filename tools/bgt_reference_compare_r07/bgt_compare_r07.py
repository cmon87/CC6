#!/usr/bin/env python3
import collections as C, datetime as dt, gzip, hashlib, json, pathlib as P, sys, zipfile
from zoneinfo import ZoneInfo
from lxml import etree as E
import numpy as np
import shapely
from shapely.geometry import Polygon, MultiPolygon, shape, box
G='{http://www.opengis.net/gml}'
I='{http://www.geostandaarden.nl/imgeo/2.1/simple/gml31}'
KINDS=('pand','waterdeel'); BBOX=[113000,481000,120000,488000]; AREA=box(*BBOX)
def sha(b):return hashlib.sha256(b).hexdigest()
def need(v,m):
    if not v:raise ValueError(m)
def time(s):
    if not s:return None
    t=dt.datetime.fromisoformat(s)
    if t.tzinfo is None:t=t.replace(tzinfo=ZoneInfo('Europe/Amsterdam'))
    return t.astimezone(dt.timezone.utc).isoformat()
def active(p):return p['end'] is None and p['termination'] is None and p['status']=='bestaand' and p['plus_status'] in (None,'bestaand')
def coords(r):
    need(r is not None and r.text,'missing posList');need(r.get('srsDimension','2')=='2','dimension')
    a=np.fromstring(r.text,sep=' ');need(len(a)>=4 and len(a)%2==0 and np.isfinite(a).all(),'invalid coordinates');return a.reshape(-1,2)
def arc(a):
    # Densify through the specified middle point; sagitta <= 1 mm.
    need(len(a)==3,'unsupported arc control count')
    u=a[1]-a[0];v=a[2]-a[0];mat=2*np.stack([u,v]);need(abs(np.linalg.det(mat))>1e-12,'degenerate arc')
    c=np.linalg.solve(mat,[u@u,v@v])+a[0];r=np.linalg.norm(a[0]-c)
    t=np.arctan2((a-c)[:,1],(a-c)[:,0]);ccw=(t[2]-t[0])%(2*np.pi);mid=(t[1]-t[0])%(2*np.pi);sign=1 if mid<=ccw else -1
    step=min(np.pi/18,2*np.arccos(max(-1,1-.001/r)));out=[]
    for i in range(2):
        d=sign*((sign*(t[i+1]-t[i]))%(2*np.pi));n=max(1,int(np.ceil(abs(d)/step)));ang=np.linspace(t[i],t[i]+d,n+1);part=c+r*np.stack([np.cos(ang),np.sin(ang)],axis=1);part[0]=a[i];part[-1]=a[i+1];out.extend(part if i==0 else part[1:])
    return np.array(out)
def ring(el):
    r=el.find(G+'LinearRing/'+G+'posList')
    if r is not None:a=coords(r)
    else:
        segs=el.findall('.//'+G+'segments');need(segs,'unsupported ring');parts=[]
        for seg in segs:
            for e in seg:
                c=coords(e.find(G+'posList'))
                if e.tag==G+'Arc':c=arc(c)
                else:need(e.tag==G+'LineStringSegment','unknown curve '+e.tag)
                if parts:need(np.array_equal(parts[-1][-1],c[0]),'disconnected segment');c=c[1:]
                parts.append(c)
        a=np.concatenate(parts)
    need(len(a)>=4 and np.array_equal(a[0],a[-1]),'open ring');return a
def geometry(el):
    g=el.find(I+'geometrie2d');need(g is not None,'missing geometry')
    for node in g.iter():
        s=node.get('srsName');need(s is None or s.endswith((':28992','/28992')),'unexpected CRS '+str(s))
    ps=[Polygon(ring(p.find(G+'exterior')),[ring(x) for x in p.findall(G+'interior')]) for p in g.iter(G+'Polygon')];need(ps,'missing polygon');return ps[0] if len(ps)==1 else MultiPolygon(ps)
def gml(el):
    get=lambda k:el.findtext(I+k) or None
    p={'id':get('identificatie.lokaalID'),'registration':time(get('tijdstipRegistratie')),'end':time(get('eindRegistratie')),'termination':time(get('objectEindTijd')),'status':get('bgt-status'),'plus_status':get('plus-status'),'publication':time(get('LV-publicatiedatum')),'level':get('relatieveHoogteligging')};need(p['id'] and get('identificatie.namespace')=='NL.IMGeo' and p['registration'] and p['status'],'identity/status');return p,geometry(el)
def ogc(f):
    p=f['properties'];return {'id':p['lokaal_id'],'registration':time(p['tijdstip_registratie']),'end':time(p['eind_registratie']),'termination':time(p['termination_date']),'status':p['status'],'plus_status':p['plus_status'],'publication':time(p['lv_publicatiedatum']),'level':str(p['relatieve_hoogteligging'])}
def compare(root,audit_zip,reference,receipt):
    rec=json.loads(receipt.read_text());raw=reference.read_bytes();need(sha(raw)==rec['archive']['sha256'] and len(raw)==rec['archive']['bytes'],'reference hash');need(rec['request']['bbox_rd']==BBOX,'bbox')
    with zipfile.ZipFile(audit_zip) as z:audit=json.loads(z.read('CC6_BGT_AUDIT_R07.json'))
    need(audit['bbox_rd']==BBOX and audit['verified_layers']==98 and audit['status']['integrity']=='PASS','audit gate')
    expected={(x['tile'],x['kind']):x['sha256'] for x in audit['layer_results']};seen=set();old={k:{} for k in KINDS};hist={k:C.defaultdict(list) for k in KINDS}
    for f in sorted(root.rglob('*.gz')):
        raw=f.read_bytes();d=json.loads(gzip.decompress(raw));k=d['kind'];key=('_'.join(map(str,d['bbox_rd'][:2])),k);need(key not in seen and sha(raw)==expected[key],'audited payload mismatch');seen.add(key)
        for feat in d['features']:
            p=ogc(feat);ident=p['id'];v=feat['properties']['version']
            if not any(q['version']==v for q in hist[k][ident]):hist[k][ident].append({**p,'version':v})
            if active(p) and ident not in old[k]:old[k][ident]=(p,shape(feat['geometry']))
    need(seen==set(expected),'missing tiles');need(all(set(old[k])==set(audit['active_ids'][k]) for k in KINDS),'audit ID mismatch')
    result={'schema':1,'stage':'independent-reference-comparison-r07','base_ref':'542a70ba5b0c7a8e18853769d46bd11ca7909e7a','bbox_rd':BBOX,'archive_sha256':rec['archive']['sha256'],'audit_sha256':sha(audit_zip.read_bytes()),'script_sha256':sha(P.Path(__file__).read_bytes()),'environment':{'python':sys.version,'shapely':shapely.__version__,'geos':shapely.geos_version_string,'lxml':E.LXML_VERSION,'numpy':np.__version__},'criteria':{'scope':'exact polygon intersection, touch only separate','active':'end registration and object end absent, BGT status bestaand, plus status absent or bestaand','timestamp':'naive GML Europe/Amsterdam, OGC UTC','geometry':'topological equality; GML arcs linearized at <=1 mm sagitta; no repair'},'kinds':{}}
    with zipfile.ZipFile(reference) as z:
        for k in KINDS:
            counts=C.Counter();ref={};rh=C.defaultdict(list);invalid=[];dups=[];touch=[];diff=[];tags=C.Counter()
            with z.open('bgt_'+k+'.gml') as stream:
                for _,member in E.iterparse(stream,events=('end',),tag=G+'featureMember',resolve_entities=False,no_network=True,huge_tree=False):
                    el=member[0];counts['all']+=1
                    for e in el:tags[e.tag.split('}')[-1]]+=1
                    p,g=gml(el);ident=p['id'];a=active(p)
                    if g.intersects(AREA):
                        counts['intersecting']+=1;rh[ident].append(p)
                        if not g.is_valid or g.is_empty or g.area<=0:invalid.append({'id':ident,'registration':p['registration'],'active':a,'reason':shapely.is_valid_reason(g)})
                        if a:
                            counts['active_intersecting']+=1
                            if ident in ref:dups.append({'id':ident,'versions':[ref[ident][0],p]})
                            else:ref[ident]=(p,g)
                            if g.touches(AREA):touch.append(ident)
                    elif a:counts['active_outside']+=1
                    member.clear()
                    while member.getprevious() is not None:del member.getparent()[0]
            a=set(old[k]);b=set(ref);common=a&b
            for ident in sorted(common):
                p,g=old[k][ident];q,h=ref[ident];attrs={x:[p[x],q[x]] for x in ('registration','end','termination','status','plus_status','level','publication') if p[x]!=q[x]};eq=g.equals(h);counts['geometry_equal']+=eq;counts['registration_equal']+=p['registration']==q['registration']
                if attrs or not eq:
                    item={'id':ident,'attributes':attrs,'geometry_equal':eq}
                    if not eq and g.is_valid and h.is_valid:item.update(symmetric_difference_m2=g.symmetric_difference(h).area,hausdorff_m=g.hausdorff_distance(h),ogc_area_m2=g.area,reference_area_m2=h.area)
                    diff.append(item)
            only_ogc=[{'id':i,'ogc':old[k][i][0],'reference_history':rh[i]} for i in sorted(a-b)];only_ref=[{'id':i,'reference':ref[i][0],'ogc_history':hist[k][i],'touch_only':i in touch} for i in sorted(b-a)]
            result['kinds'][k]={'counts':dict(counts),'ogc_unique_active':len(a),'reference_unique_active':len(b),'common':len(common),'only_ogc':only_ogc,'only_reference':only_ref,'different_common':diff,'invalid_reference':invalid,'multiple_active_reference':dups,'touch_only_reference':touch,'gml_tags':dict(tags)}
            print(k,dict(counts),'OGC',len(a),'ref',len(b),'common',len(common),'only OGC',len(only_ogc),'only ref',len(only_ref),'different',len(diff),'invalid',len(invalid),'duplicate',len(dups),flush=True)
    result['source_coverage']='INCONCLUSIVE';return result
if __name__=='__main__':
    r=compare(*map(P.Path,sys.argv[1:5]))
    with P.Path(sys.argv[5]).open('x') as f:json.dump(r,f,ensure_ascii=False,indent=2,allow_nan=False)
