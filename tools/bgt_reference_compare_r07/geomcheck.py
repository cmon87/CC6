#!/usr/bin/env python3
import json,gzip,sys,collections as C,pathlib as P,zipfile,hashlib,time
from lxml import etree as E
import shapely
from shapely.geometry import shape
from bgt_compare_r07 import geometry,ogc,active,sha,need,G,I

def run(k,root,ids,reference,output):
    ref=json.loads(ids.read_text());needed=set(ref['current_reference']);curves={x['id'] for x in ref['curves'] if x['inside']};old={}
    for f in root.rglob('*.gz'):
        d=json.loads(gzip.decompress(f.read_bytes()))
        if d['kind']!=k:continue
        for x in d['features']:
            p=ogc(x);i=p['id']
            if i in needed and i not in old and active(p):old[i]=shape(x['geometry'])
    need(set(old)==needed,'source mismatch');seen=set();diff=[];counts=C.Counter();err=[]
    with zipfile.ZipFile(reference) as z,z.open('bgt_'+k+'.gml') as f:
        for _,m in E.iterparse(f,events=('end',),tag=G+'featureMember',resolve_entities=False,no_network=True,huge_tree=False):
            el=m[0];i=el.findtext(I+'identificatie.lokaalID');p=ref['current_reference'].get(i)
            if p is not None and el.findtext(I+'tijdstipRegistratie')==p['registration'] and not el.findtext(I+'eindRegistratie') and not el.findtext(I+'objectEindTijd'):
                need(i not in seen,'duplicate version');seen.add(i)
                try:
                    g=old[i];h=geometry(el);curve=i in curves;prefix='curve_' if curve else 'linear_';counts[prefix+'count']+=1
                    if not h.is_valid or h.is_empty or h.area<=0:
                        err.append({'id':i,'reason':shapely.is_valid_reason(h)});counts[prefix+'invalid']+=1
                    elif g.equals_exact(h,1e-9,normalize=True) or g.equals(h):counts[prefix+'equal']+=1
                    else:
                        counts[prefix+'different']+=1
                        delta=g.symmetric_difference(h).area;denom=g.union(h).area
                        diff.append({'id':i,'curve':curve,'symmetric_difference_m2':delta,'relative_difference':delta/denom if denom else None,'area_ogc':g.area,'area_reference':h.area,'bounds_delta_m':max(abs(a-b) for a,b in zip(g.bounds,h.bounds))})
                except Exception as e:err.append({'id':i,'error':str(e)})
                if len(seen)%10000==0:print(k,len(seen),dict(counts),flush=True)
            m.clear()
            while m.getprevious() is not None:del m.getparent()[0]
    need(seen==needed,'missing reference versions');out={'kind':k,'counts':dict(counts),'checked':len(seen),'differences':diff,'errors':err,'archive_sha256':sha(reference.read_bytes()),'reference_ids_sha256':sha(ids.read_bytes()),'curve_linearization_sagitta_m':.001,'geometry_exact_tolerance_m':1e-9,'scope':'topological equality or normalized coordinate equality; symmetric difference for unequal objects; no source mutation'};output.write_text(json.dumps(out,indent=2));print(k,dict(counts),'errors',len(err),'diff',len(diff),flush=True)
if __name__=='__main__':run(sys.argv[1],*map(P.Path,sys.argv[2:6]))
