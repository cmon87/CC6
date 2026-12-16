#!/usr/bin/python3
"""Build a deterministic overlay on the pinned R08 geometry. Never edit inputs."""
import csv, io, sys, json, zipfile, tarfile, gzip, hashlib, math, re, platform
from pathlib import Path
from collections import Counter
import numpy as np
from lxml import etree
from PIL import Image
from scipy.spatial import cKDTree as KD
import world_r08 as w
from world_r08 import need, local, rd, gdal

cfg=w.config('config/world_r08a.json')
criteria=cfg['criteria']
def encode(d):
    return json.dumps(d,separators=(',',':'),allow_nan=False,default=lambda v:v.item()).encode()

def bundle(out,stem,files):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as archive:
        for name,value in files.items():
            archive.writestr(zipfile.ZipInfo(name),value,compress_type=zipfile.ZIP_DEFLATED)
    data=b.getvalue()
    name='CC6_R08A_'+stem+'_'+w.sha(data)[:12]+'.zip'
    with (out/name).open('xb') as f:f.write(data)
    return dict(name=name,sha256=w.sha(data),bytes=len(data))

def key(bgt):
    return 'CC6P'+w.sha(('NL.IMGeo/'+bgt).encode())[:16].upper()

def register(src,base):
    with zipfile.ZipFile(src/'bgt.zip') as z:
        ids=set(json.loads(z.read('CC6_BGT_AUDIT_R07.json'))['active_ids']['pand'])
    need(len(ids)==criteria['buildings'],'BGT scope')
    found={}
    with zipfile.ZipFile(src/'extract.zip') as z,z.open('bgt_pand.gml') as f:
        for _,e in etree.iterparse(f,events=['end'],tag='{*}Pand',resolve_entities=False,no_network=True):
            def get(n):return e.findtext('{*}'+n)
            i=get('identificatie.lokaalID')
            if i in ids and not get('objectEindTijd') and not get('eindRegistratie'):
                bag=get('identificatieBAGPND') or ''
                need(i not in found,'ambiguous BGT version')
                found[i]=bag if re.fullmatch('[0-9]{16}',bag) else ''
            e.getparent().clear()
    need(ids==set(found) and len({key(i) for i in ids})==len(ids),'BGT join/collision')
    # R08 metadata precedes float32 degeneracy filtering. Reconstruct the surviving
    # triangles and require identical XZ vertex order before attaching any ID.
    from region_transition_r07j import read
    with zipfile.ZipFile(src/'K.zip') as z:
        records=json.loads(gzip.decompress(z.read('layers/central_vector_records.json.gz')))['features']['building_level0']
    shapes={r['properties']['lokaal_id']:r['geometry'] for r in records}
    j,b=w.glb(zipfile.ZipFile(src/'world.zip').read('world.glb'))
    p=next(m for m in j['meshes'] if m['name']=='roofs')['primitives'][0]
    faces=read(j,b,p['attributes']['POSITION'])[read(j,b,p['indices']).reshape(-1,3)]
    visible=set(); keys=[]; start=cursor=0
    for i,bag,candidate,matched,floor,top,method,first,n in base['buildings']:
        need(i not in visible and found[i]==bag and first==start and n>0,'roof join')
        g=w.geom(shapes[i]).Intersection(w.rect(116200,483800,1200,1200))
        if not g.IsValid():g=g.MakeValid()
        t=local(np.array(list(w.triangulate(g)))[:,:,:2])
        a=t[:,1]-t[:,0];b=t[:,2]-t[:,0]
        t=t[a[:,0]*b[:,1]!=a[:,1]*b[:,0]]
        actual=faces[cursor:cursor+len(t)]
        need(len(t) and np.array_equal(t,actual[:,:,[0,2]]) and np.max(np.abs(actual[:,:,1]-top))<.001,'roof sequence')
        start+=n;visible.add(i);keys.append([key(i),cursor,len(t)]);cursor+=len(t)
    need(cursor==len(faces)==28032 and len(keys)==criteria['visible'],'roof coverage')
    buf=io.StringIO();rows=csv.writer(buf,delimiter=';')
    rows.writerow(['cc6_id','bgt_lokaal_id','bag_pand_id','bag_zoekcode','r08_volume','model_id'])
    for i in sorted(ids,key=lambda x:(x not in visible,x)):
        b=found[i]
        rows.writerow([key(i),i,b,'NL.IMBAG.Pand.'+b if b else '',int(i in visible),''])
    bags=Counter(v for v in found.values() if v)
    return keys,buf.getvalue().encode(),dict(ids=len(ids),bag=sum(bags.values()),missing=len(ids)-sum(bags.values()),
        shared_bag=sum(n>1 for n in bags.values()),visible=len(keys),roof_faces=cursor,filtered=start-cursor)

def winter(web):
    models=json.loads(web['bomen3d_r30.json'])['modellen']
    atlas=json.loads(web['bomen_atlas_r30.json'])['modellen']
    pixels=np.array(Image.open(io.BytesIO(web['bomen_atlas_r30.png'])))[:,:,3]
    b=web['bomen3d_r30.bin']
    need(len(models)==len(atlas)==11 and pixels.shape==(768,2048),'atlas')
    for m,a in zip(models,atlas):
        n=m['nv'];v=np.frombuffer(b,'<f4',n*3,m['o']).reshape(n,3)
        idx=np.frombuffer(b,'<u2',m['ni'],m['oi'])
        need(m['naam']==a['naam'] and idx.max()<n and np.isfinite(v).all() and
             v[:,1].min()==0 and abs(v[:,1].max()-m['h'])<.001,'tree dimensions')
        m['views']=[]
        for cell in a['cel']:
            x=cell%8*256;y=cell//8*256
            rows=np.where(pixels[y:y+256,x:x+256]>=40)[0]
            m['views'].append([x,y+int(rows.min()),y+int(rows.max())+1])
    return models

def vegetation(src,sample,base,legacy,offset):
    raw=legacy('trees')['trees']; trees=[]
    for i,x,y,z,k,h in base['trees']:
        r=raw[int(i.split(':')[1])]
        need(np.linalg.norm(offset+r[::2][:2]-[x,z])<.01 and k==r[3] and abs(h-r[4])<.01,'tree join')
        model=((3,4),(4,5),(3,5),(0,0),(6,6),(1,2))[k][int(r[6])%2]
        trees.append([model,r[5]])
    need(len(trees)==criteria['trees'],'tree count')
    points=np.array([r[1:4:2] for r in base['trees']]);registered=KD(points)
    heights=np.array([r[5] for r in base['trees']])
    def tif(mid):
        ds=gdal.Open('/vsizip/'+str((src/'L.zip').resolve())+'/candidate/vegetation_'+mid+'candidates_50cm.tif')
        need(ds.GetGeoTransform()==(116200,.5,0,485000,0,-.5) and ds.GetSpatialRef().GetAuthorityCode(None)=='28992','CIR grid')
        return ds.ReadAsArray()
    masks=tif('');h=tif('height_')[0]
    stats=dict(registered=len(trees),range_m=[heights.min(),heights.max()]); extra=[]
    for b,(kind,s,min_pixels,limit) in enumerate([('canopy',8,12,2.5),('scrub',4,5,.45)]):
        ok=(masks[b]>0)&(masks[3]>0)&(masks[4]>0)&np.isfinite(h)&(h>=limit)
        def blocks(arr):
            return arr.reshape(2400//s,s,2400//s,s).transpose(0,2,1,3).reshape(-1,s*s)
        ids=np.flatnonzero(blocks(ok).sum(1)>=min_pixels)
        peak=np.argmax(blocks(np.where(ok,h,-1))[ids],axis=1)
        row=ids//(2400//s)*s+peak//s; col=ids%(2400//s)*s+peak%s
        xy=local(np.column_stack([116200.25+col*.5,484999.75-row*.5]))
        d,i=registered.query(xy)
        keep=d>(np.clip(heights[i]*.26,1.8,7) if not b else 1.)
        ground=sample(xy[keep]); hs=h[row,col][keep]
        accepted=np.isfinite(ground)
        stats[kind]=dict(cells=len(ids),near_tree=int((~keep).sum()),unsupported=int((~accepted).sum()),placed=int(accepted.sum()))
        for (x,z),y,height in zip(xy[keep][accepted],ground[accepted],hs[accepted]):
            extra.append([round(float(a),3) for a in (x,y,z,height)]+[b])
    need(all(stats[k]['placed'] for k in ('scrub','canopy')),'missing vegetation')
    return trees,extra,stats

def street(p):
    x,y=rd(p)
    return 116595<x<116845 and abs(484452+.094*(x-116600)-y)<26

def tracks(src,sample):
    paths=[]
    for f in json.loads((src/'spoor.json').read_bytes()):
        attr=f['properties']
        if attr['functie']!='tram' or attr['eind_registratie']:continue
        need(f['geometry']['type']=='LineString','track geometry')
        p=local(f['geometry']['coordinates'])
        v=np.concatenate([np.linspace(a,b,max(1,math.ceil(np.linalg.norm(a-b)/2)),endpoint=False)
                          for a,b in zip(p,p[1:])]+[p[-1:]])
        need(((rd(v)>=[113000,481000])&(rd(v)<=[120000,488000])).all(),'track scope')
        paths.append([attr['lokaal_id'],v])
    need(len(paths)==criteria['tracks'],'tram count')
    result=[]; gaps=0
    points=np.concatenate([p for i,p in paths])
    height=sample(points);valid=np.isfinite(height)
    near=KD(points[valid])
    start=0
    for i,p in paths:
        h=height[start:start+len(p)].copy(); start+=len(p)
        ok=np.isfinite(h);gaps+=int((~ok).sum())
        if not ok.all():
            for n in (0,len(p)-1):
                if not ok[n]:
                    distance,m=near.query(p[n]);need(distance<50,'unanchored track')
                    h[n]=height[valid][m];ok[n]=True
            h=np.interp(np.arange(len(h)),np.flatnonzero(ok),h[ok])
        result.append([i,np.round(np.column_stack([p[:,0],h,p[:,1]]),3).tolist()])
    return result,gaps

def infrastructure(src,web,sample,base,legacy,offset,rails):
    rows=[];things=[]; stats={}
    for file in ('paal','straatmeubilair'):
        for f in json.loads(gzip.decompress((src/(file+'.gz')).read_bytes()))['features']:
            attr=f['properties'];k=attr['plus_type']
            if k not in ('abri','reclamezuil','lichtmast','lichtpunt','haltepaal','verkeersregelinstallatiepaal'):continue
            need(not attr.get('eind_registratie'),'inactive')
            (rows if k in ('lichtmast','lichtpunt') else things).append((attr['lokaal_id'],k,local(f['geometry']['coordinates'])))
    for rec in json.loads(gzip.decompress((src/'amsterdam.gz').read_bytes()))['records']:
        f=rec['source_feature']
        rows.append((rec['cc6_id'],f['properties']['bouwtype'],local(f['geometry']['coordinates'])))
    need(len(rows)==len(set(i for i,k,p in rows))==criteria['lights'],'light keys')
    pts=np.array([p for i,k,p in rows])
    stats['sources']=dict(Counter(k for i,k,p in rows))
    stats['within_30cm_pairs']=len(KD(pts).query_pairs(.3))
    # Compare R30 with current objects, never silently merge alternate vintages.
    raw=web['lampen_r28.bin'];n=len(raw)//9
    old=np.frombuffer(raw,'<f4',2*n).reshape(2,n).T*[1,-1]
    old=old[((rd(old)>=[113000,481000])&(rd(old)<=[120000,488000])).all(1)]
    stats['r30']=dict(clipped=len(old),outside_3m=int((KD(pts).query(old)[0]>3).sum()))
    lamps=legacy('lamps')['lamps']; info=lamps+legacy('ring_lamps')['lamps']
    arm=legacy('lamp_heads')['arm'];need(len(arm)==len(lamps),'arm join')
    d,idx=KD(np.array(info)[:,[0,2]]+offset).query(pts)
    def ground(q):
        h=sample(q);good=np.isfinite(h)
        # Keep unsupported point features as labelled approximations near decks and water.
        if not good.all():h[~good]=h[good][KD(q[good]).query(q[~good])[1]]
        return h,good
    h,valid=ground(pts)
    lights=[];street_ids=[];suspended=[];unknown=0
    for j,(i,k,p) in enumerate(rows):
        dx=dz=0.;t=k
        if k=='lichtmast':
            m=int(idx[j]);a=info[m]
            if d[j]<=1 and a[4] and a[3] in (0,1,2):
                t=('main','local','path')[a[3]]
                if m<len(arm) and t!='path':
                    u,v,r=arm[m];dx=u*r;dz=v*r
            else:t='mast';unknown+=1
        if k=='Overspanning':suspended.append(j)
        if street(p):street_ids.append(j)
        x,z=p
        lights.append([i,t,*[round(float(a),3) for a in [x,h[j],z,dx,dz]],int(valid[j])])
    stats.update(unmatched_mast=unknown,estimated_ground=int((~valid).sum()),shapes=dict(Counter(r[1] for r in lights)))
    # Cross street cables use Amsterdam anchor points. Support offsets are provisional.
    strip=sorted([j for j in street_ids if j in suspended],key=lambda j:pts[j,0])
    need(len(strip)==criteria['street_pairs']*2 and len(street_ids)-len(strip)==criteria['street_poles'],'street sample')
    contact=[y+6 for _,path in rails for x,y,z in path if street([x,z])]
    contact.extend(y for i,path in base['lines'] if i.startswith('wire:') for x,y,z in path if street([x,z]))
    need(len(contact)>50,'contact line control')
    wires=[];ends=[]
    def cable(ids,left,right,height,source=None):
        ends.extend([left,right])
        wires.append([ids,round(float(height),3),source])
        for j in ids:lights[j].append(round(float(height),3))
    # Municipal overhead layer. Match the closest segment in RD, rejecting
    # ambiguous and distant anchors. Store the original polyline and cable height.
    with zipfile.ZipFile(src/'ovl.zip') as archive:
        doc=json.loads(archive.read('ovl.json'))
        hits=int(etree.fromstring(archive.read('count.xml')).get('numberMatched'))
    need(hits==doc['numberReturned']==len(set(f['id'] for f in doc['features']))==4946 and
         doc['crs']['properties']['name'].endswith('::28992'),'WFS coverage')
    spans=[];groups={};distances=[]
    for f in doc['features']:
        attr=f['properties']
        if attr['kabeltype']!='Spandraad':continue
        path,=f['geometry']['coordinates']
        spans.append([f['id'],int(attr['hoogte'])/100,local(path).astype(float)])
    need(len(spans)==1634,'span count')
    a=np.concatenate([p[:-1] for i,hgt,p in spans])
    v=np.concatenate([np.diff(p,axis=0) for i,hgt,p in spans])
    den=np.maximum(np.sum(v*v,1),1e-10)
    owner=np.repeat(np.arange(len(spans)),[len(p)-1 for i,hgt,p in spans])
    for j in suspended:
        p=pts[j]
        ratio=np.clip(np.sum((p-a)*v,1)/den,0,1)
        error=np.sum((a+v*ratio[:,None]-p)**2,1);m=error.argmin()
        if error[m]>.25**2:continue
        line=int(owner[m])
        if np.any((error<=(error[m]+.001))&(owner!=line)):continue
        distances.append(math.sqrt(error[m]))
        groups.setdefault(line,[]).append((m+ratio[m],j))
    street_heights=[]
    for line,entries in groups.items():
        name,height,path=spans[line]
        ids=[j for order,j in sorted(entries)]
        if set(ids).intersection(strip):
            need(len(ids)==2 and set(ids).issubset(strip),'street span match')
            street_heights.append(height)
        cable(ids,path[0],path[-1],float(np.median(h[ids]))+height,
              [name,height,np.round(path,3).tolist()])
    need(sorted(street_heights)==[8]+[10]*8 and all(len(lights[j])==9 for j in strip),'Louwesweg geometry')
    stats['municipal']=dict(features=hits,spans=len(spans),matched_spans=len(groups),
        matched_lamps=len(distances),max_offset_m=round(max(distances),4))
    stats['louwesweg']=dict(rows=street_ids,pairs=len(strip)//2,height_m=street_heights,contact_samples=len(contact),
        min_lens_above_max_contact_m=round(min(lights[j][-1] for j in strip)-.55-max(contact),3))
    # Elsewhere prefer legacy spans. Unknown attachment ends stay estimates.
    spans=np.array(legacy('span_wires')).reshape(-1,2,2)+offset
    mid=KD(spans.mean(1));matched=0
    for j in suspended:
        if len(lights[j])>8:continue
        p=pts[j];a,b=spans[mid.query(p,k=8)[1]].transpose(1,0,2)
        v=b-a;ratio=np.sum((p-a)*v,1)/np.maximum(np.sum(v*v,1),.01)
        dist=np.linalg.norm(a+v*ratio[:,None]-p,axis=1)
        dist[(ratio<.05)|(ratio>.95)]=999;m=dist.argmin()
        if dist[m]<1.5:left,right=a[m],b[m];matched+=1
        else:continue
        cable([j],left,right,h[j]+8.6)
    group=KD(pts[suspended])
    for j in suspended:
        if len(lights[j])>8:continue
        p=pts[j];ds,ns=group.query(p,k=4)
        v=pts[suspended[ns[1]]]-p
        if ds[1]<16 and ds[1]>2:
            k=suspended[ns[1]]
            if len(lights[k])==8 and k not in strip:
                cable([j,k],p-v*7/ds[1],p+v+v*7/ds[1],max(h[j],h[k])+8.6);continue
        u=np.array([-v[1],v[0]])/ds[1] if ds[1]>.1 else np.array([1.,0.])
        cable([j],p-u*10,p+u*10,h[j]+8.6)
    need(sorted(j for ids,y,source in wires for j in ids)==suspended,'cable coverage')
    eh,ev=ground(np.array(ends))
    poles=[i for i,row in enumerate(rows) if row[1]=='lichtmast']
    mast_dist,mast_id=KD(pts[poles]).query(ends)
    for n,r in enumerate(wires):
        source=r.pop()
        for k in (n*2,n*2+1):
            x,z=ends[k];r.append([round(float(t),3) for t in (x,eh[k],z)]+[poles[mast_id[k]] if mast_dist[k]<.5 else -1])
        r.append(source)
    stats.update(cables=len(wires),legacy_spans=matched,estimated_anchor_ground=int((~ev).sum()))
    shelters=np.array(json.loads(web['palen_r30.json'])['abri_posities'])
    tree=KD(shelters[:,:2]*[1,-1]);count=0
    items=[];yg,ok=ground(np.array([p for i,k,p in things]))
    signals=KD(np.array([a[1:4:2] for a in base['signals']]))
    for n,(i,k,p) in enumerate(things):
        angle=0
        if k=='abri':
            distance,m=tree.query(p)
            if distance<1:angle=-math.radians(shelters[m,2]);count+=1
        if k=='verkeersregelinstallatiepaal' and signals.query(p)[0]<1:continue
        items.append([i,k,*[round(float(a),3) for a in (p[0],yg[n],p[1],angle)]])
    stats.update(props=dict(Counter(r[1] for r in items)),shelter_angles=count,estimated_prop_ground=int((~ok).sum()))
    return lights,wires,items,stats

def main(src,out):
    out.mkdir(exist_ok=False)
    for name,r in cfg['inputs'].items():need(w.sha((src/name).read_bytes())==r['sha256'],name)
    with zipfile.ZipFile(src/'world.zip') as archive:
        base=json.loads(archive.read('instances.json'))
        offset=np.array(json.loads(archive.read('report.json'))['placements']['legacy_xz_offset_m'])
        j,b=w.glb(archive.read('world.glb'))
    for m in j['meshes']:
        if m['name'] in ('central','region'):
            v,u,f=w.mesh(j,b,m)
            setattr(w,'central' if m['name']=='central' else 'regional',(v,f))
    sample=w.sampler()
    with tarfile.open(src/'cc51.tgz') as t:
        web={n:t.extractfile('labs/world/r25/web/'+n).read() for n in
             ['bomen3d_r30.json','bomen3d_r30.bin','bomen_atlas_r30.json','bomen_atlas_r30.png','palen_r30.json','lampen_r28.bin']}
    r=zipfile.ZipFile(src/'R.zip')
    def legacy(n):return json.loads(r.read(next(a for a in r.namelist() if a.endswith('radion_'+n+'.json'))))
    models=winter(web)
    trees,extra,veg=vegetation(src,sample,base,legacy,offset)
    print(veg,flush=True)
    rails,gaps=tracks(src,sample)
    lights,cables,items,infra=infrastructure(src,web,sample,base,legacy,offset,rails)
    print(infra,flush=True)
    ids,table,build=register(src,base)
    stats=dict(vegetation=veg,infra=infra,buildings=build,tracks=len(rails),interpolated_track_points=gaps)
    data=dict(stats=stats,roofs=ids,trees=trees,extra=extra,models=models,lights=lights,cables=cables,items=items,rails=rails)
    files={'layers.json':encode(data),'atlas.png':web['bomen_atlas_r30.png'],'near.bin':web['bomen3d_r30.bin']}
    evidence=dict(stats=stats,register=bundle(out,'PANDEN',{'CC6_R08A_PANDEN.csv':table}),overlay=bundle(out,'LAYERS',files),
        files={n:w.sha(data) for n,data in files.items()},python=platform.python_version(),gdal=gdal.VersionInfo(),numpy=np.__version__,
        scipy=w.scipy.__version__,native='NOT_RUN',physical_identity='INCONCLUSIVE')
    (out/'evidence_r08a.json').write_text(json.dumps(json.loads(encode(evidence)),indent=2)+'\n')

if __name__=='__main__':main(*map(Path,sys.argv[1:]))
