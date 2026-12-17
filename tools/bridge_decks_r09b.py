"""CPU regeneration of four actual BGT deck footprints; all elevations provisional."""
import argparse,hashlib,json,math,statistics,zipfile
from collections import Counter,defaultdict
from pathlib import Path
import numpy as np
from audit_surface_r09b import Surface,region
from world_zones_r09a import OX,OY,read_glb,sha,SOURCES,require

SOURCE_SHA='f4cee98fb10bb25095023025b350ec7dbd0acd93caa872c6555a437e2791f25c'

def active(f):
 p=f['properties'];return p['eind_registratie'] is None and p['termination_date'] is None and p['status']=='bestaand'
def ring(poly,x,y):
 return bool(sum((a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0] for a,b in zip(poly,poly[1:]))%2)
def polygons(f):
 g=f['geometry'];return [g['coordinates']] if g['type']=='Polygon' else g['coordinates'] if g['type']=='MultiPolygon' else []
def covers(f,x,y):return any(ring(p[0],x,y) and not any(ring(h,x,y) for h in p[1:]) for p in polygons(f))
def area(p):return abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(p,p[1:]+p[:1])))/2

def triangulate(coords,n):
 def cross(a,b,c):
  a,b,c=(coords[i] for i in (a,b,c));return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
 def inside(t,i,eps=1e-8):return min(cross(t[j],t[(j+1)%3],i) for j in range(3))>=-eps
 signed=sum(coords[i][0]*coords[(i+1)%n][1]-coords[(i+1)%n][0]*coords[i][1] for i in range(n));rim=list(range(n)) if signed>0 else list(reversed(range(n)));tri=[]
 while len(rim)>3:
  for j,b in enumerate(rim):
   t=[rim[j-1],b,rim[(j+1)%len(rim)]]
   if cross(*t)>1e-10 and not any(inside(t,k) for k in rim if k not in t):tri.append(t);rim.pop(j);break
  else:raise ValueError('ear clipping failed')
 require(cross(*rim)>1e-10,'last ear');tri.append(rim)
 for i in range(n,len(coords)):
  contained=[t for t in tri if inside(t,i)];require(contained,'interior rail control missing from footprint');new=[]
  for t in tri:
   if t not in contained:new.append(t);continue
   for j in range(3):
    candidate=[t[j],t[(j+1)%3],i]
    if cross(*candidate)>1e-10:new.append(candidate)
  tri=new
 return [[a,c,b] for a,b,c in tri]

def main(world,overlay,source,out):
 for p,h in [(world,SOURCES['r08_integrated_world']['asset']['sha256']),(overlay,SOURCES['r08a_world']['asset']['sha256']),(source,SOURCE_SHA)]:require(sha(p)==h,'pinned input '+str(p))
 with zipfile.ZipFile(world) as w,zipfile.ZipFile(overlay) as o,zipfile.ZipFile(source) as s:
  require(all(x.testzip() is None for x in (w,o,s)),'CRC');m=read_glb(w.read('world.glb'));data=json.loads(o.read('layers.json'));meta=json.loads(s.read('manifest.json'));all_pages=meta['pages']+[p for x in meta['offset_road_queries'] for p in x['pages']];require(all(hashlib.sha256(s.read(p['file'])).hexdigest()==p['sha256'] for p in all_pages),'source page hash');decks=[f for f in json.loads(s.read('overbruggingsdeel_01.json'))['features'] if active(f) and f['properties']['type_overbruggingsdeel']=='dek'];rails={f['properties']['lokaal_id']:f for f in json.loads(s.read('spoor_01.json'))['features'] if active(f)};roads=[f for p in all_pages if 'wegdeel' in p['file'] for f in json.loads(s.read(p['file']))['features'] if active(f)]
 surf={n:Surface(m[n]) for n in ('central','region','water')}
 def land(x,z):return surf['central'].heights(x,z)+surf['region'].heights(x,z)
 def wet(x,z):return surf['water'].heights(x,z)
 hits=defaultdict(list);counts=Counter();tracks=data['rails'];by_id={f['properties']['lokaal_id']:f for f in decks}
 for ident,track in tracks:
  for i,(x,y,z) in enumerate(track):
   zone=region(x,z)
   if zone is None or land(x,z) or not wet(x,z):continue
   found=[f for f in decks if covers(f,x+OX,OY-z)];require(len(found)==1,'deck match');require(ident in rails,'active rail match');f=found[0];k=f['properties']['lokaal_id'];hits[k].append(dict(track=ident,index=i,zone=zone,xyz=[x,y,z],water_clearance_m=y-statistics.mean(wet(x,z)),rail_level=rails[ident]['properties']['relatieve_hoogteligging']));counts[zone]+=1
 require(dict(counts)=={'A':11,'B':27} and len(hits)==4,'expected known rail support deficit')
 result=[]
 for ident,points in sorted(hits.items()):
  f=by_id[ident];p=polygons(f);require(len(p)==1 and len(p[0])==1,'simple deck polygon only');boundary=[(round(x-OX,6),round(OY-y,6)) for x,y in p[0][0][:-1]];n=len(boundary);require(len(set(boundary))==n,'unique ring')
  ctrl={}
  for hit in points:
   x,y,z=hit['xyz'];old=ctrl.setdefault((x,z),y);require(abs(old-y)<.001,'coincident rail conflict')
  # Assign boundary heights by nearest weighted rail proxy, with nearby terrain evidence if compatible.
  lo,hi=min(ctrl.values()),max(ctrl.values());xyz=[];support=[]
  for x,z in boundary:
   weights=[(1/max(.1,math.hypot(x-a,z-b))**2,y) for (a,b),y in ctrl.items()]; y=sum(w*h for w,h in weights)/sum(w for w,h in weights);h=land(x,z)
   if h and max(h)-min(h)<.001 and lo-.3<=statistics.mean(h)<=hi+.3:y=statistics.mean(h)+.025;support.append('land_proxy')
   else:support.append('rail_interpolation_proxy')
   xyz.append([x,round(y,6),z])
  xyz.extend([x,y,z] for (x,z),y in ctrl.items());coords=np.array([[x,z] for x,y,z in xyz]);tri=triangulate(coords,n)
  edges=Counter(tuple(sorted((t[i],t[(i+1)%3]))) for t in tri for i in range(3));require({e for e,v in edges.items() if v==1}=={tuple(sorted((i,(i+1)%n))) for i in range(n)},'boundary coverage');require(max(edges.values())==2,'manifold top');actual=sum(area([tuple(coords[i]) for i in t]) for t in tri);expected=area(boundary);require(abs(actual-expected)<1e-6,'footprint area')
  require(all(i in {i for t in tri for i in t} for i in range(n,len(xyz))),'rail controls in top');require(all(min(h['water_clearance_m'] for h in points)>.5 for _ in [0]),'enough clearance at known samples')
  result.append(dict(id=ident,version=f['properties']['version'],zone_counts=dict(Counter(h['zone'] for h in points)),footprint_m2=round(expected,5),positions=xyz,top_indices=[i for t in tri for i in t],boundary_count=n,boundary_height_sources=support,thickness_m=.25,controls=points,clearance_min_m=round(min(h['water_clearance_m'] for h in points),3)))
 offsets=[]
 for kind in ('lights','items'):
  for r in data[kind]:
   ident,k,x,y,z,*_=r
   if region(x,z) is None or k in ('Onderbouw','Opbouw','Overspanning','Schijnwerper'):continue
   h=land(x,z)
   if not h or max(h)-min(h)>.001 or abs(y-statistics.mean(h))<=.05:continue
   matched=[f for f in roads+decks if covers(f,x+OX,OY-z)];unique={f['properties']['lokaal_id']:f for f in matched};matches=[dict(id=f['properties']['lokaal_id'],kind=f['properties'].get('functie',f['properties'].get('type_overbruggingsdeel')),level=f['properties']['relatieve_hoogteligging']) for f in unique.values()];row=dict(id=ident,kind=k,old_y=y,terrain_y=round(statistics.mean(h),6),dy_m=round(y-statistics.mean(h),6),matches=matches,decision='HOLD')
   if ident=='G0363.2e54596028c4495d91f6a217b736c6a1':
    require(any(a['kind']=='voetpad' and a['level']==0 for a in matches),'abri footpath');samples=[]
    for dx in (-2.1,0,2.1):
     for dz in (-.93,0,.93):
      v=land(x+dx,z+dz);require(v and max(v)-min(v)<.001,'abri footprint land');samples.append(statistics.mean(v))
    require(max(samples)-min(samples)<.05,'abri footprint gradient');row.update(decision='candidate_height_to_existing_ground',new_y=round(statistics.mean(h),3),footprint_y_range=[min(samples),max(samples)])
   offsets.append(row)
 require(len(offsets)==5 and sum(r['decision']!='HOLD' for r in offsets)==1,'five offset findings')
 report=dict(schema='cc6.bridge.support.r09b/1',status='PASS CPU geometry; height and visuals INCONCLUSIVE',inputs=[sha(world),sha(overlay),sha(source)],rail_samples=dict(counts),decks=result,offsets=offsets,native='NOT_RUN',scope='Actual BGT footprints and existing rail proxies; not surveyed heights. No changes outside A/B.')
 with out.open('x') as f:json.dump(report,f,indent=2);f.write('\n')
 print('PASS',len(result),'decks',dict(counts),'top triangles',sum(len(d['top_indices'])//3 for d in result),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__)
 for n in ('world','overlay','source','output'):p.add_argument(n,type=Path)
 a=p.parse_args();main(a.world,a.overlay,a.source,a.output)
