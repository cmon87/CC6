#!/usr/bin/env python3
"""CC6 pilot geographic envelopes; no facade or lighting design."""
import argparse, gzip, hashlib, json, pathlib, struct, platform
import numpy as np
import rasterio, shapely
from rasterio.features import rasterize
from shapely.geometry import shape, box, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from shapely import constrained_delaunay_triangles
from scipy import ndimage

ORIGIN=(116736.927,484336.787); BBOX=(116487,484087,116987,484587)
EXPECTED={'pand':'c9643fa9ed362924bc201618e392617fb63cc42c4c8ad9331eab6b7ed11d5aa5','dsm':'b5c685ad8bcf325a4db0f9f9d91529233e8e27ef1ec5a738b63f81372645b792'}
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def need(ok,msg):
    if not ok: raise ValueError(msg)
def read(p,band=1):
    with rasterio.open(p) as d:
        need(d.crs.to_epsg()==28992 and d.shape==(1000,1000) and tuple(d.transform)[:6]==(.5,0,116487,0,-.5,484587),'grid mismatch')
        return d.read(band),d.transform

def current(f):
    p=f['properties'];return p['eind_registratie'] is None and p['termination_date'] is None and p['status']=='bestaand' and p['plus_status'] in (None,'bestaand')
def local(x,y,h): return [x-ORIGIN[0],h,ORIGIN[1]-y]
class Mesh:
    def __init__(self):self.p=[];self.i=[]
    def tri(self,a,b,c):
        n=len(self.p);self.p.extend((a,b,c));self.i.extend((n,n+1,n+2))
    def roof(self,p,h):
        tris=constrained_delaunay_triangles(p).geoms
        need(abs(sum(t.area for t in tris)-p.area)<max(1e-6,p.area*1e-7),'roof area mismatch')
        for t in tris:
            t=orient(t,1);a,b,c=list(t.exterior.coords)[:3]
            self.tri(*[local(*q,h) for q in (a,b,c)])
    def walls(self,p,base,roof):
        p=orient(p,1)
        for ring in [p.exterior,*p.interiors]:
            v=list(ring.coords)
            for a,b in zip(v,v[1:]):
                if a==b:continue
                A,B,C,D=local(*a,base),local(*b,base),local(*b,roof),local(*a,roof)
                self.tri(A,B,C);self.tri(A,C,D)
    def arrays(self):
        p=np.array(self.p,dtype='<f4');i=np.array(self.i,dtype='<u4');need(len(p)>0 and np.isfinite(p).all(),'invalid mesh');t=p[i.reshape(-1,3)];n=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]);length=np.linalg.norm(n,axis=1);need((length>1e-8).all(),'degenerate triangles');return p,i,np.repeat(n/length[:,None],3,axis=0).astype('<f4')

def glb(mesh,path,color,name):
    p,i,n=mesh.arrays();buf=bytearray();views=[];acc=[]
    for a,target,typ,component in [(p,34962,'VEC3',5126),(n,34962,'VEC3',5126),(i,34963,'SCALAR',5125)]:
        raw=a.tobytes();views.append({'buffer':0,'byteOffset':len(buf),'byteLength':len(raw),'target':target});buf.extend(raw);acc.append({'bufferView':len(views)-1,'componentType':component,'count':len(a),'type':typ})
    acc[0].update(min=p.min(0).tolist(),max=p.max(0).tolist());acc[2].update(min=[int(i.min())],max=[int(i.max())])
    j={'asset':{'version':'2.0','generator':'CC6 geographic envelopes R03'},'scene':0,'scenes':[{'nodes':[0]}],'nodes':[{'mesh':0,'name':name}],'meshes':[{'primitives':[{'attributes':{'POSITION':0,'NORMAL':1},'indices':2,'material':0}]}],'materials':[{'name':name,'doubleSided':True,'pbrMetallicRoughness':{'baseColorFactor':color,'metallicFactor':0,'roughnessFactor':.9}}],'buffers':[{'byteLength':len(buf)}],'bufferViews':views,'accessors':acc,'extras':{'rd_origin':ORIGIN,'axes':'RH X east Y up Z south','bbox_rd':BBOX,'purpose':'diagnostic envelope only'}}
    raw=json.dumps(j,separators=(',',':')).encode();raw+=b' '*((-len(raw))%4);path.write_bytes(struct.pack('<4sII',b'glTF',2,28+len(raw)+len(buf))+struct.pack('<I4s',len(raw),b'JSON')+raw+struct.pack('<I4s',len(buf),b'BIN\0')+buf)
    return {'vertices':len(p),'triangles':len(i)//3,'bounds':[p.min(0).tolist(),p.max(0).tolist()],'sha256':sha(path),'bytes':path.stat().st_size}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--pand',type=pathlib.Path,required=True);ap.add_argument('--dsm',type=pathlib.Path,required=True);ap.add_argument('--terrain',type=pathlib.Path,required=True);ap.add_argument('--out',type=pathlib.Path,required=True);a=ap.parse_args()
    for k,h in EXPECTED.items():need(sha(getattr(a,k))==h,k+' SHA mismatch')
    report=json.loads((a.terrain/'report.json').read_text());need(sha(a.terrain/'report.json')=='3bafc7d37873d883a55f023be3a473ff9666819f8ec4baefb76d4236d40bffd3','R02 report mismatch')
    for k in ['ground_candidate.tif','water_mask.tif','water_preview_proxy.tif']:
        need(sha(a.terrain/k)==report['outputs'][k]['sha256'],k+' hash')
    ground,tr=read(a.terrain/'ground_candidate.tif');dsm,_=read(a.dsm);mask,_=read(a.dsm,2);need(np.array_equal(np.isfinite(dsm),mask==1),'DSM mask')
    water,_=read(a.terrain/'water_mask.tif');wz,_=read(a.terrain/'water_preview_proxy.tif');water=water.astype(bool)
    d=json.load(gzip.open(a.pand,'rt')); fs=[f for f in d['features'] if current(f)];need(len(fs)==194,'active count')
    a.out.mkdir(parents=True,exist_ok=False); buildings=Mesh(); watermesh=Mesh(); rec=[]
    for f in fs:
        p=f['properties'];g=shape(f['geometry']);need(g.is_valid and p['relatieve_hoogteligging']==0,'invalid footprint');g=g.intersection(box(*BBOX));parts=[g] if g.geom_type=='Polygon' else [q for q in g.geoms if q.geom_type=='Polygon']
        r={'id':p['lokaal_id'],'bag_id':p.get('bag_pnd'),'footprint_m2':g.area,'parts':[]};rec.append(r)
        for part in parts:
            # Exact footprint; samples >= 0.5 m from boundary where available.
            m=rasterize([(part,1)],out_shape=ground.shape,transform=tr).astype(bool);inner=ndimage.binary_erosion(m);usable=inner&np.isfinite(dsm)&np.isfinite(ground);allvalid=m&np.isfinite(dsm)&np.isfinite(ground)
            mode='interior';sel=usable
            if sel.sum()<5:sel=allvalid;mode='edge_included'
            rr={'area_m2':part.area,'sample_count':int(sel.sum()),'sampling':mode,'status':'INCONCLUSIVE'};r['parts'].append(rr)
            if sel.sum()<3 or not (m&np.isfinite(ground)).any():rr['reason']='insufficient raster samples';continue
            heights=dsm[sel]-ground[sel]; base=float(np.min(ground[m&np.isfinite(ground)]))-.15;roof=float(np.median(dsm[sel])); rel=float(np.median(heights));q10,q90=np.quantile(heights,[.1,.9]);rr.update(base_m=base,roof_m=roof,median_relative_m=rel,relative_p10_p90_m=[float(q10),float(q90)],valid_fraction=float(sel.sum()/max(1,m.sum())))
            if not (1.5<=rel<=100 and roof>base+1):rr['reason']='relative height outside candidate range';continue
            buildings.roof(part,roof);buildings.walls(part,base,roof);rr['status']='CANDIDATE';rr['height_confidence']='LOW' if mode!='interior' or q90-q10>3 else 'MEDIUM'
        r['status']='CANDIDATE' if r['parts'] and all(x['status']=='CANDIDATE' for x in r['parts']) else 'INCONCLUSIVE'
    # Water raster cells combined into row runs, exact 0.5 m mask area; no verified water level.
    need(np.isfinite(wz[water]).all(),'water proxy missing'); count=0
    for y,row in enumerate(water):
        xs=np.flatnonzero(row)
        if not len(xs):continue
        starts=np.r_[0,np.flatnonzero((np.diff(xs)!=1)|(wz[y,xs[1:]]!=wz[y,xs[:-1]]))+1]; ends=np.r_[starts[1:],len(xs)]
        for l,r in zip(starts,ends):
            x0,x1=int(xs[l]),int(xs[r-1]+1); h=float(wz[y,x0])+.025; X0=BBOX[0]+x0*.5;X1=BBOX[0]+x1*.5;Y1=BBOX[3]-y*.5;Y0=Y1-.5
            watermesh.roof(box(X0,Y0,X1,Y1),h);count+=x1-x0
    need(count==int(water.sum()),'water mask coverage')
    bm=glb(buildings,a.out/'buildings.glb',[.64,.66,.68,1],'BGT AHN envelopes');wm=glb(watermesh,a.out/'water.glb',[.12,.28,.36,1],'Water proxy diagnostic')
    result={'schema':1,'git_parent':'e70f15c9c05e305868a53489ca4c7f6b29347011','script_sha256':sha(__file__),'source_sha256':{**EXPECTED,'terrain_report':sha(a.terrain/'report.json')},'origin':ORIGIN,'bbox':BBOX,'building_count':len(rec),'complete_building_candidates':sum(r['status']=='CANDIDATE' for r in rec),'incomplete_buildings':sum(r['status']!='CANDIDATE' for r in rec),'parts_candidate':sum(p['status']=='CANDIDATE' for r in rec for p in r['parts']),'parts_low_confidence':sum(p.get('height_confidence')=='LOW' for r in rec for p in r['parts']),'buildings':rec,'building_mesh':bm,'water_mesh':wm,'water_cells':count,'water_area_m2':count*.25,'water_level':'INCONCLUSIVE','roof_geometry':'flat envelope, not actual roof shape','height_truth':'INCONCLUSIVE','native':'NOT_RUN','tool_versions':{'python':platform.python_version(),'numpy':np.__version__,'shapely':shapely.__version__,'rasterio':rasterio.__version__}}
    (a.out/'volumes_report.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='buildings'},indent=2))
if __name__=='__main__':main()
