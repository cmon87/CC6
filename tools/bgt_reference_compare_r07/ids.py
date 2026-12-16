#!/usr/bin/env python3
"""Independent PDOK delivery comparison. Read-only; no replacement of source geometry."""
import collections as C, datetime as dt, hashlib, json, pathlib as P, sys, zipfile
from zoneinfo import ZoneInfo
from lxml import etree as E
import numpy as np
import shapely
from shapely.geometry import box
from bgt_compare_r07 import geometry,gml,ogc,active,sha,need,G,I,BBOX,AREA

def run(kind,audit_zip,ref,receipt,output):
    r=json.loads(receipt.read_text()); need(sha(ref.read_bytes())==r['archive']['sha256'],'archive identity');need(r['request']['bbox_rd']==BBOX,'bbox')
    with zipfile.ZipFile(audit_zip) as z:audit=json.loads(z.read('CC6_BGT_AUDIT_R07.json'))
    need(audit['bbox_rd']==BBOX and audit['verified_layers']==98 and audit['status']['integrity']=='PASS','audit gate')
    old=set(audit['active_ids'][kind]); cur={};history=C.defaultdict(list);counts=C.Counter();unknown=[];duplicates=[];invalid=[];curves=[];boundary=[];outside=[];tags=C.Counter()
    with zipfile.ZipFile(ref) as z,z.open('bgt_'+kind+'.gml') as f:
        for _,m in E.iterparse(f,events=('end',),tag=G+'featureMember',resolve_entities=False,no_network=True,huge_tree=False):
            el=m[0];counts['all']+=1
            get=lambda k:el.findtext(I+k) or None
            ident=get('identificatie.lokaalID');p={'id':ident,'registration':get('tijdstipRegistratie'),'publication':get('LV-publicatiedatum'),'end':get('eindRegistratie'),'termination':get('objectEindTijd'),'status':get('bgt-status'),'plus_status':get('plus-status'),'level':get('relatieveHoogteligging')};need(ident and get('identificatie.namespace')=='NL.IMGeo' and p['registration'] and p['status'],'identity/status')
            history[ident].append(p)
            if active(p):
                counts['active_all']+=1;geo=el.find(I+'geometrie2d');need(geo is not None,'geometry')
                arr=[np.fromstring(x.text,sep=' ').reshape(-1,2) for x in geo.iter(G+'posList')];need(arr and all(np.isfinite(a).all() for a in arr),'coordinates');a=np.concatenate(arr);lo=a.min(0);hi=a.max(0)
                need(0<=lo[0]<=hi[0]<=300000 and 280000<=lo[1]<=hi[1]<=630000,'RD plausibility')
                iscurve=geo.find('.//'+G+'Arc') is not None
                for node in geo.iter():
                    if node.get('srsName') and not node.get('srsName').endswith((':28992','/28992')):raise ValueError('CRS')
                # Entire control point bbox strictly inside implies intersection for linear geometries.
                if not iscurve and lo[0]>=BBOX[0] and lo[1]>=BBOX[1] and hi[0]<=BBOX[2] and hi[1]<=BBOX[3]:inside=True;counts['linear_inside']+=1
                elif not iscurve and (hi[0]<BBOX[0] or hi[1]<BBOX[1] or lo[0]>BBOX[2] or lo[1]>BBOX[3]):inside=False;counts['linear_outside']+=1
                else:
                    try:
                        g=geometry(el);inside=g.intersects(AREA);counts['exact_or_arc_linearized']+=1
                        if iscurve:curves.append({'id':ident,'inside':bool(inside)})
                        if inside and g.touches(AREA):boundary.append(ident)
                        if inside and not g.is_valid:invalid.append({'id':ident,'reason':shapely.is_valid_reason(g)})
                    except Exception as e:unknown.append({'id':ident,'error':str(e)});inside=False
                if inside:
                    if ident in cur:duplicates.append(ident)
                    cur[ident]=p
                elif ident in old:outside.append(ident)
            m.clear()
            while m.getprevious() is not None:del m.getparent()[0]
            if counts['all']%50000==0:print(kind,dict(counts),flush=True)
    a=set(cur);missing=sorted(old-a);extra=sorted(a-old)
    out={'kind':kind,'bbox_rd':BBOX,'archive_sha256':r['archive']['sha256'],'audit_sha256':sha(audit_zip.read_bytes()),'counts':dict(counts),'ogc':len(old),'reference':len(a),'common':len(old&a),'only_ogc':[{'id':i,'history':history[i]} for i in missing],'only_reference':[cur[i] for i in extra],'unknown':unknown,'multiple_current':duplicates,'touch_only':boundary,'curves':curves,'invalid_boundary_or_curves':invalid,'old_id_outside':outside,'current_reference':cur}
    output.write_text(json.dumps(out,separators=(',',':'),ensure_ascii=False));print(kind,{k:v for k,v in out.items() if k in ('counts','ogc','reference','common')},'only OGC',len(missing),'only reference',len(extra),'unknown',len(unknown),'dups',len(duplicates),flush=True)
if __name__=='__main__':run(sys.argv[1],*map(P.Path,sys.argv[2:6]))
