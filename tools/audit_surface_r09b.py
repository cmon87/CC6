"""Independent CPU readback of R08 terrain/water and R08A ground anchors in A/B."""
import argparse
import gzip
import json
import math
import statistics
import zipfile
from collections import defaultdict, Counter
from pathlib import Path
from world_zones_r09a import CX, CZ, OX, OY, SOURCES, read_glb, require, sha

STEP = 5.0
EPS = 1e-7


def barycentric_height(a,b,c,x,z):
    ax,ay,az=a; bx,by,bz=b; cx,cy,cz=c
    det=(bx-ax)*(cz-az)-(bz-az)*(cx-ax)
    if abs(det)<1e-15: return None
    s=((x-ax)*(cz-az)-(z-az)*(cx-ax))/det
    t=((bx-ax)*(z-az)-(bz-az)*(x-ax))/det
    if s < -EPS or t < -EPS or s+t > 1+EPS: return None
    return ay+s*(by-ay)+t*(cy-ay)


class Surface:
    def __init__(self, mesh):
        self.pos,self.idx=mesh; self.grid=defaultdict(list)
        for i in range(0,len(self.idx),3):
            a,b,c=(self.pos[k] for k in self.idx[i:i+3]); xs=(a[0],b[0],c[0]); zs=(a[2],b[2],c[2])
            x0,x1=min(xs),max(xs); z0,z1=min(zs),max(zs)
            if x1<CX-751 or x0>CX+751 or z1<CZ-751 or z0>CZ+751: continue
            for u in range(math.floor(x0/STEP),math.floor(x1/STEP)+1):
                for v in range(math.floor(z0/STEP),math.floor(z1/STEP)+1): self.grid[u,v].append(i)

    def heights(self,x,z):
        result=[]
        for i in self.grid.get((math.floor(x/STEP),math.floor(z/STEP)),()):
            a,b,c=(self.pos[k] for k in self.idx[i:i+3]); h=barycentric_height(a,b,c,x,z)
            if h is not None: result.append(h)
        return result


def region(x,z):
    d=max(abs(x-CX),abs(z-CZ)); return 'A' if d<=250 else 'B' if d<=750 else None


def main(world,layers,k,output):
    refs=[SOURCES['r08_integrated_world']['asset'],SOURCES['r08a_world']['asset'],SOURCES['r07k_geographic_layers']['evidence']]
    for path,ref in zip((world,layers,k),refs): require(path.stat().st_size==ref['bytes'] and sha(path)==ref['sha256'],'input identity')
    with zipfile.ZipFile(world) as w,zipfile.ZipFile(layers) as l,zipfile.ZipFile(k) as g:
        require(all(z.testzip() is None for z in (w,l,g)),'CRC')
        mesh=read_glb(w.read('world.glb')); base=json.loads(w.read('instances.json')); overlay=json.loads(l.read('layers.json')); prior=json.loads(w.read('report.json'))
        water_source=json.loads(gzip.decompress(g.read('layers/central_water_triangles.json.gz')))
        geographic=json.loads(g.read('layers/report.json'))
    surfaces={name:Surface(mesh[name]) for name in ('central','region','water')}
    def probe(x,z):
        land=surfaces['central'].heights(x,z)+surfaces['region'].heights(x,z); wet=surfaces['water'].heights(x,z)
        return land,wet
    grid={a:Counter() for a in ('A','B')}; examples=defaultdict(list)
    for xi in range(150):
        for zi in range(150):
            x=CX-745+xi*10; z=CZ-745+zi*10; a=region(x,z); land,wet=probe(x,z)
            key='land_and_water' if land and wet else 'land' if land else 'water' if wet else 'neither'
            grid[a][key]+=1
            if len(land)>1 and max(land)-min(land)>.001: grid[a]['land_height_conflict_gt_1mm']+=1
            if key=='neither' and len(examples[a])<20: examples[a].append([round(x+OX,3),round(OY-z,3)])
    metrics={}; outliers=[]
    def anchors(name,rows):
        result={a:Counter() for a in ('A','B')}; deltas={a:[] for a in ('A','B')}
        for ident,x,y,z in rows:
            a=region(x,z)
            if a is None: continue
            land,wet=probe(x,z); c=result[a]; c['total']+=1
            if not land: c['water_only' if wet else 'no_support']+=1; continue
            if max(land)-min(land)>.001: c['ambiguous_height']+=1; continue
            d=y-statistics.mean(land); deltas[a].append(abs(d)); c['land_supported']+=1
            if abs(d)>.05: c['offset_gt_5cm']+=1
            if abs(d)>.25:
                c['offset_gt_25cm']+=1
                outliers.append({'layer':name,'zone':a,'id':ident,'rd':[round(x+OX,3),round(OY-z,3)],'dy_m':round(d,4)})
        metrics[name]={a:{**result[a],'max_abs_offset_m':round(max(deltas[a],default=0),5),'median_abs_offset_m':round(statistics.median(deltas[a]),5) if deltas[a] else None} for a in ('A','B')}
    anchors('base_trees',((r[0],*r[1:4]) for r in base['trees']))
    anchors('base_poles',((r[0],*r[1:4]) for r in base['poles']))
    anchors('base_signals',((r[0],*r[1:4]) for r in base['signals']))
    anchors('overlay_lights',((r[0],*r[2:5]) for r in overlay['lights'] if r[1] not in ('Onderbouw','Opbouw','Overspanning','Schijnwerper')))
    anchors('overlay_items',((r[0],*r[2:5]) for r in overlay['items']))
    anchors('rail_vertices',((r[0]+':'+str(i),*p) for r in overlay['rails'] for i,p in enumerate(r[1])))
    water={a:Counter() for a in ('A','B')}; water_errors=[]
    missing_area={a:0.0 for a in ('A','B')}; max_missing_area={a:0.0 for a in ('A','B')}
    require(len(water_source['objects'])==len(prior['water']['objects']),'water objects')
    for obj in water_source['objects']:
        expected=prior['water']['objects'][obj['id']]['estimated_m']
        for t in obj['triangles_rd']:
            x=sum(p[0] for p in t)/3-OX; z=OY-sum(p[1] for p in t)/3; a=region(x,z)
            if a is None: continue
            water[a]['samples']+=1; land,wet=probe(x,z)
            if not wet:
                water[a]['missing']+=1
                p,q,r=t; area=abs((q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0]))/2
                missing_area[a]+=area; max_missing_area[a]=max(max_missing_area[a],area)
            elif min(abs(y-expected) for y in wet)>.002: water[a]['level_mismatch_gt_2mm']+=1
            elif max(wet)-min(wet)>.002: water[a]['multiple_levels']+=1
            else: water[a]['expected_estimate_found']+=1; continue
            if len(water_errors)<30: water_errors.append({'id':obj['id'],'zone':a,'rd':[round(x+OX,3),round(OY-z,3)],'expected_estimate_m':expected,'mesh_heights':wet})
    outliers.sort(key=lambda r:abs(r['dy_m']),reverse=True)
    result={'schema':'cc6.surface.audit.r09b/1','inputs':[r['sha256'] for r in refs], 'grid_10m_centres':grid,'grid_no_support_examples_rd':examples,'anchor_metrics':metrics,'largest_25cm_offsets':outliers[:30],'water_source_triangle_centroids':water,'missing_centroid_source_triangle_area_m2':missing_area,'max_missing_centroid_source_triangle_area_m2':max_missing_area,'water_errors_examples':water_errors,'historical_seam':prior['terrain']['prior_unresolved_xyz'],'historical_seam_delta_m':prior['terrain']['known_internal_delta_m'],'scope':'CPU readback only, A/B centre samples not exhaustive topology; 5/25cm thresholds are diagnostic not acceptance. Missing-centroid source triangle area is not measured hole area. Anchor offsets do not imply incorrect bridges or poles; water checks stored estimated levels not official water levels. Road polygons not independently available in K vectors; mask provenance remains partial.','status':'INCONCLUSIVE','native':'NOT_RUN'}
    with output.open('x',encoding='utf-8',newline='\n') as f: json.dump(result,f,indent=2,sort_keys=True); f.write('\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('world','layers','k','output'): p.add_argument(arg,type=Path)
    a=p.parse_args();main(a.world,a.layers,a.k,a.output)
