#!/usr/bin/env python3
"""R07 geographic pilot: observed DTM preservation, provisional DSM building envelopes, separate water footprints. No renderer or facade work."""
import argparse, gzip, hashlib, json, pathlib as P, platform, zipfile
import numpy as np
import rasterio, scipy, shapely, trimesh
from rasterio.features import rasterize
from rasterio.windows import from_bounds
from rasterio.io import MemoryFile
from scipy import ndimage, sparse
from scipy.sparse.linalg import spsolve
from shapely.geometry import shape, box, mapping
from shapely.ops import unary_union
BBOX=(116487,484087,116987,484587); ORIGIN=(116736.927,484336.787); STEP=.5; N=1000
AREA=box(*BBOX); GRID=ndimage.generate_binary_structure(2,1)
EXPECTED={'dtm':'9f7598ec341188367c001448cdf2eb76c263ab66d3e6b9538b8348240b3233bc','dsm':'891278db411cd1f5e9b1af144b6d82ebb8d9c2b5426eb5789b96e3d2b65780d3','pand':'fcda6ab6335e9683caeebee339c718d8f11a554cfc0cd71059c8ebc1ddd5fa37','waterdeel':'d5f63d8f079e30f8ae43809b1a148196a41a54011b1d20fa4413a5faba249467','r02':'b57d0c0bdc398544a7eb08b326b88e7388f308e2d7a131cccafe46d33cdd71d7'}
REF='18169baed6fc935f1a9dbd30074e25f1dd2ad603'
CRITERIA={'land_holdout':{'width_m':[16,32,48],'min_blocks':3,'p95_abs_m':.5,'abs_bias_m':.1,'coverage':1.},'ground_max_distance_m':{'open':12.,'building':50.},'building_screen':{'interior_inset_m':.5,'min_surface_samples':8,'min_surface_coverage':.7,'min_ground_coverage':.95,'height_plausibility_m':[1.5,80.]},'scope':'screening, not independent roof-height accuracy; flat envelope candidate, not final architecture; water levels not inferred'}
def sha(p):return hashlib.sha256(P.Path(p).read_bytes()).hexdigest()
def need(ok,msg):
    if not ok:raise ValueError(msg)
def read_ahn(p):
    with rasterio.open(p) as d:
        need(d.crs.to_epsg()==28992 and d.shape==(2000,2000) and d.count==2 and tuple(d.transform)[:6]==(.5,0,116000,0,-.5,485000),'AHN grid');w=from_bounds(*BBOX,transform=d.transform);a,m=d.read(window=w);tr=d.window_transform(w);need(a.shape==(N,N) and np.array_equal(np.isfinite(a),m==1),'AHN validity mask');return a,tr,d.profile.copy()
def read_geo(p):
    d=json.loads(gzip.decompress(p.read_bytes()));need(d['bbox_rd']==[116000,484000,117000,485000] and d['requested_crs']=='http://www.opengis.net/def/crs/EPSG/0/28992','BGT source grid');out=[]
    for f in d['features']:
        q=f['properties']
        if q['eind_registratie'] is None and q['termination_date'] is None and q['status']=='bestaand' and q['plus_status'] in (None,'bestaand'):
            g=shape(f['geometry']);need(g.is_valid and g.geom_type in ('Polygon','MultiPolygon'),'BGT topology');
            if g.intersects(AREA) and g.intersection(AREA).area>0:out.append((q['lokaal_id'],q['version'],q['relatieve_hoogteligging'],g))
    need(len({x[0] for x in out})==len(out) and all(x[2]==0 for x in out),'pilot ID/relative level; do not flatten other levels');return sorted(out,key=lambda x:x[0])
def mask(fs,tr):return rasterize([(g,1) for g in fs],out_shape=(N,N),transform=tr).astype(bool)
def solve(a,water,building):
    # Same four-neighbour water-barrier Dirichlet method as R02; new source requires new holdout.
    land=~water;known=land&np.isfinite(a);dist=ndimage.distance_transform_edt(~known)*STEP
    target=land&~known&((dist<=12)|(building&(dist<=50)))
    labels,_=ndimage.label(target,GRID);touch=np.unique(labels[ndimage.binary_dilation(known,GRID)&target]);target&=np.isin(labels,touch[touch>0]);idx=np.full(a.shape,-1,np.int32);idx[target]=np.arange(target.sum(),dtype=np.int32)
    ys,xs=np.where(target);n=len(ys);b=np.zeros(n);degree=np.zeros(n);rr=[];cc=[]
    for dy,dx in ((-1,0),(1,0),(0,-1),(0,1)):
        yy=ys+dy;xx=xs+dx;j=np.flatnonzero((yy>=0)&(yy<N)&(xx>=0)&(xx<N));Y=yy[j];X=xx[j];i=idx[Y,X];unk=i>=0;obs=known[Y,X];degree[j[unk|obs]]+=1;rr.append(j[unk]);cc.append(i[unk]);b[j[obs]]+=a[Y[obs],X[obs]]
    out=np.full(a.shape,np.nan,np.float32);out[known]=a[known]
    if n:
        mat=sparse.coo_matrix((np.concatenate([degree,*[-np.ones(len(r)) for r in rr]]),(np.concatenate([np.arange(n),*rr]),np.concatenate([np.arange(n),*cc]))),shape=(n,n)).tocsr();v=spsolve(mat,b);need(np.isfinite(v).all() and np.max(np.abs(mat@v-b))<1e-6,'harmonic residual');out[target]=v
    prov=np.zeros(a.shape,np.uint8);prov[known]=1;prov[target&~building]=2;prov[target&building]=3;prov[water]=4
    need(np.array_equal(out[known],a[known]) and not np.isfinite(out[water]).any(),'measured/water invariant');return out,prov,dist
def holdout(a,water,building):
    rng=np.random.default_rng(20261215);valid=np.isfinite(a)&~water&~building;results=[]
    for size in (32,64,96):
        frac=ndimage.uniform_filter(valid.astype(np.float32),size=size,mode='constant');coords=np.argwhere(frac>.99);rng.shuffle(coords);blocks=[];hidden=np.zeros(a.shape,bool);fake=building.copy()
        for y,x in coords:
            y0=y-size//2;x0=x-size//2;y1=y0+size;x1=x0+size
            if min(y0,x0)<1 or y1>=N or x1>=N or any(not(y1+10<=Y0 or y0>=Y1+10 or x1+10<=X0 or x0>=X1+10) for Y0,X0,Y1,X1 in blocks):continue
            sl=np.s_[y0:y1,x0:x1];hidden[sl]=valid[sl];fake[sl]=True;blocks.append((y0,x0,y1,x1))
            if len(blocks)==8:break
        if not blocks:results.append({'width_m':size*STEP,'blocks':0,'status':'INCONCLUSIVE'});continue
        tr=a.copy();tr[hidden]=np.nan;pred,_,_=solve(tr,water,fake);ok=hidden&np.isfinite(pred);err=pred[ok]-a[ok];coverage=float(ok.sum()/hidden.sum());p95=float(np.quantile(np.abs(err),.95));bias=float(err.mean());results.append({'width_m':size*STEP,'blocks':len(blocks),'hidden':int(hidden.sum()),'predicted':int(ok.sum()),'coverage':coverage,'p95_abs_m':p95,'bias_m':bias,'status':'PASS' if len(blocks)>=3 and coverage==1 and p95<=.5 and abs(bias)<=.1 else 'INCONCLUSIVE'})
    return results
def raster_out(path,a,tr,profile,nodata):
    p=profile.copy();p.update(height=N,width=N,count=1,transform=tr,dtype=str(a.dtype),nodata=nodata,compress='deflate',tiled=True,blockxsize=256,blockysize=256)
    with rasterio.open(path,'w',**p) as d:d.write(a,1)
    with rasterio.open(path) as d:need(d.crs.to_epsg()==28992 and d.transform==tr and np.array_equal(d.read(1),a,equal_nan=True),'raster readback')
def triangulate(g):
    ts=list(shapely.constrained_delaunay_triangles(g).geoms);need(ts and abs(sum(t.area for t in ts)-g.area)<=max(1e-6,g.area*1e-8),'triangle area');need(g.covers(unary_union(ts)) or g.symmetric_difference(unary_union(ts)).area<=max(1e-6,g.area*1e-8),'triangle coverage');return ts
def volume(g,base,roof):
    meshes=[]
    for poly in (g.geoms if g.geom_type=='MultiPolygon' else [g]):
        verts=[];faces=[];index={}
        for t in triangulate(poly):
            face=[]
            for x,y in list(t.exterior.coords)[:3]:
                k=(x-ORIGIN[0],y-ORIGIN[1]);
                if k not in index:index[k]=len(verts);verts.append(k)
                face.append(index[k])
            faces.append(face)
        m=trimesh.creation.extrude_triangulation(np.array(verts),np.array(faces),roof-base);v=m.vertices.copy();m.vertices=np.column_stack([v[:,0],v[:,2]+base,-v[:,1]]);need(m.is_watertight and m.is_winding_consistent and m.volume>0 and abs(m.volume-poly.area*(roof-base))<=max(1e-5,poly.area*(roof-base)*1e-7),'volume topology');meshes.append(m)
    return trimesh.util.concatenate(meshes)
def quant(v):return [float(x) for x in np.quantile(v,[.1,.5,.9])]
def main():
    p=argparse.ArgumentParser();[p.add_argument('--'+k,type=P.Path,required=True) for k in EXPECTED];p.add_argument('--out',type=P.Path,required=True);a=p.parse_args()
    for k,h in EXPECTED.items():need(sha(getattr(a,k))==h,k+' hash')
    d,tr,profile=read_ahn(a.dtm);s,tr2,_=read_ahn(a.dsm);need(tr==tr2,'DTM DSM alignment');build=read_geo(a.pand);water=read_geo(a.waterdeel);bm=mask([x[3] for x in build],tr);wm=mask([x[3] for x in water],tr);need(not(bm&wm).any(),'ground mask overlap');print('Masks',len(build),len(water),flush=True)
    with zipfile.ZipFile(a.r02) as z:
        oldrep=json.loads(z.read('report.json'));old={}
        for n in ('ground_candidate','ground_provenance','building_mask','water_mask'):
            b=z.read(n+'.tif');need(hashlib.sha256(b).hexdigest()==oldrep['outputs'][n+'.tif']['sha256'],'R02 output hash');
            with MemoryFile(b) as mf,mf.open() as ds:need(ds.transform==tr,'old alignment');old[n]=ds.read(1)
    measured=old['ground_provenance']==1;joint=measured&np.isfinite(d);delta=np.abs(d[joint]-old['ground_candidate'][joint]);comparison={'joint_measured_cells':int(joint.sum()),'old_observed_now_missing':int((measured&~np.isfinite(d)).sum()),'new_observed_not_old':int((np.isfinite(d)&~wm&~measured).sum()),'abs_delta_m_p50_p95_p99_max':np.quantile(delta,[.5,.95,.99,1]).tolist(),'building_mask_identical':bool(np.array_equal(bm,old['building_mask'])),'water_mask_identical':bool(np.array_equal(wm,old['water_mask']))}
    print('Reconstruction',flush=True);ground,prov,dist=solve(d,wm,bm);print('Holdout',flush=True);tests=holdout(d,wm,bm);print(tests,flush=True)
    a.out.mkdir(parents=True,exist_ok=False);raster_out(a.out/'ground_candidate.tif',ground,tr,profile,np.nan);raster_out(a.out/'ground_provenance.tif',prov,tr,profile,None);raster_out(a.out/'water_mask.tif',wm.astype(np.uint8),tr,profile,None)
    scene=trimesh.Scene();rows=[];bf=[];wf=[];watertri=[]
    for ident,ver,level,g in build:
        q={'id':ident,'version':ver,'relative_level':level,'footprint_area_m2':g.area,'status':'INCONCLUSIVE'};bf.append({'type':'Feature','geometry':mapping(g),'properties':q})
        if not AREA.covers(g):q['reason']='boundary footprint requires adjacent context';rows.append(q);continue
        m=mask([g],tr);inset=g.buffer(-.5);interior=mask([inset],tr) if not inset.is_empty else np.zeros(m.shape,bool);n=int(interior.sum());vs=s[interior&np.isfinite(s)];vg=ground[m&np.isfinite(ground)];q.update(interior_cells=n,surface_samples=len(vs),surface_coverage=len(vs)/n if n else 0,ground_coverage=len(vg)/int(m.sum()) if m.any() else 0)
        if len(vs)<8 or q['surface_coverage']<.7 or q['ground_coverage']<.95:q['reason']='insufficient interior DSM or ground support';rows.append(q);continue
        lo,base,hi=quant(vg);rlo,roof,rhi=quant(vs);height=roof-base;q.update(ground_p10_p50_p90_m=[lo,base,hi],dsm_p10_p50_p90_m=[rlo,roof,rhi],envelope_height_m=height,roof_spread_m=rhi-rlo)
        if not 1.5<=height<=80:q['reason']='height outside provisional envelope screening';rows.append(q);continue
        if roof<=hi:q['reason']='surface/ground separation uncertain';rows.append(q);continue
        mesh=volume(g,base,roof);q.update(status='CANDIDATE',volume_m3=mesh.volume,faces=len(mesh.faces),watertight=bool(mesh.is_watertight));scene.add_geometry(mesh,node_name=ident,geom_name=ident);rows.append(q)
    for ident,ver,level,g in water:
        clipped=g.intersection(AREA);q={'id':ident,'version':ver,'relative_level':level,'area_m2':clipped.area,'height_status':'INCONCLUSIVE','clipped_to_pilot':not AREA.covers(g)};wf.append({'type':'Feature','geometry':mapping(g),'properties':q});ts=triangulate(clipped);watertri.append({'id':ident,'height_m':None,'triangles_rd':[[list(v) for v in list(t.exterior.coords)[:3]] for t in ts]})
    # Explicitly no water-plane elevation or combined land/water terrain mesh.
    for name,obj in [('building_footprints_rd.json',{'type':'FeatureCollection','crs_rd':'EPSG:28992','features':bf}),('water_footprints_rd.json',{'type':'FeatureCollection','crs_rd':'EPSG:28992','features':wf}),('water_triangles_rd.json',watertri)]: (a.out/name).write_text(json.dumps(obj,separators=(',',':'),allow_nan=False))
    glb=a.out/'building_envelopes.glb';need(len(scene.geometry)>0,'no candidate volumes');glb.write_bytes(scene.export(file_type='glb'));decoded=trimesh.load(glb,force='scene');need(len(decoded.geometry)==len(scene.geometry),'GLB geometry count');need(all(m.is_watertight and m.is_winding_consistent and m.volume>0 for m in decoded.geometry.values()),'GLB readback topology')
    results={'schema':1,'stage':'R07 geographic pilot','base_ref':REF,'script_sha256':sha(__file__),'environment':{'python':platform.python_version(),'rasterio':rasterio.__version__,'gdal':rasterio.__gdal_version__,'numpy':np.__version__,'scipy':scipy.__version__,'shapely':shapely.__version__,'geos':shapely.geos_version_string,'trimesh':trimesh.__version__},'criteria':CRITERIA,'inputs':EXPECTED,'bbox_rd':BBOX,'rd_origin':ORIGIN,'axes':'RH X east Y up Z south','comparison_r02':comparison,'ground_counts':{str(k):int((prov==k).sum()) for k in range(5)},'ground_holdout':tests,'ground_measured_preserved':'PASS','water_excluded':'PASS','raster_readback':'PASS','building_counts':{'total':len(rows),'candidate':sum(r['status']=='CANDIDATE' for r in rows),'deferred':sum(r['status']!='CANDIDATE' for r in rows)},'buildings':rows,'water':{'objects':len(wf),'triangles':sum(len(x['triangles_rd']) for x in watertri),'triangulation':'PASS','height_status':'INCONCLUSIVE'},'glb_readback':'PASS','vertical_datum':'INCONCLUSIVE','building_height_accuracy':'INCONCLUSIVE','production':'INCONCLUSIVE','native':'NOT_RUN','outputs':{f.name:{'sha256':sha(f),'bytes':f.stat().st_size} for f in a.out.iterdir()}}
    (a.out/'report.json').write_text(json.dumps(results,indent=2,allow_nan=False));print('Building',results['building_counts'],'Ground',results['ground_counts'],'Water',results['water'],flush=True)
if __name__=='__main__':main()
