#!/usr/bin/env python3
"""CC6 RADION pilot: offline water-aware candidate, not production terrain."""
import argparse, gzip, hashlib, io, json, pathlib, platform, struct
import numpy as np
import rasterio, scipy, shapely
from rasterio.features import rasterize
from scipy import ndimage, sparse
from scipy.sparse.linalg import spsolve
from shapely.geometry import shape, box
from shapely.ops import unary_union
from PIL import Image

EXPECTED={'dtm':'b92d376e10c4be77698f5a4b8705e5ee296b7a919d951e719986be744785d4db','pand':'c9643fa9ed362924bc201618e392617fb63cc42c4c8ad9331eab6b7ed11d5aa5','waterdeel':'c15f699cf316cede7f900af07d94ab271cf5e55892f87d6e8e7bb1788bf1e8a8','rgb':'1f4ac8154f698a1029dc5c06ed6a76d6fa6ea07f3aecf7816acfee842c4c3634'}
REF='f30e5b6240509e867c2f2181cdd9ff197f118572'
BBOX=(116487,484087,116987,484587); ORIGIN=(116736.927,484336.787)
STEP=.5; PREVIEW_STEP=2; MAX_OPEN=12.; MAX_BUILDING=50.
STRUCT=ndimage.generate_binary_structure(2,1)
def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def read_geo(path,kind,transform):
    d=json.loads(gzip.decompress(path.read_bytes()));need(d['bbox_rd']==list(BBOX) and d['requested_crs']=='EPSG:28992','BGT grid')
    fs=[];ids=[]
    for f in d['features']:
        p=f['properties']
        if p['eind_registratie'] is None and p['termination_date'] is None and p['status']=='bestaand' and p['plus_status'] in (None,'bestaand'):
            g=shape(f['geometry']);need(g.is_valid and g.geom_type in ('Polygon','MultiPolygon') and g.intersects(box(*BBOX)),'Geometry invalid/outside');need(p['relatieve_hoogteligging']==0,'Non-ground polygon requires separate handling');g=g.intersection(box(*BBOX));fs.append(g);ids.append(p['lokaal_id'])
    need(len(ids)==len(set(ids))==d['current'] and set(ids)==set(d['active_ids']),'Active version mismatch')
    m=rasterize([(g,1) for g in fs if not g.is_empty],out_shape=(1000,1000),transform=transform).astype(bool)
    return m,{'raw':d['count'],'active':len(ids),'union_area_m2':float(unary_union(fs).area),'mask_cells':int(m.sum()),'coverage':d['coverage']}

def solve(a,land,eligible):
    # Four-neighbour Dirichlet graph: never connects across a water cell.
    known=land&np.isfinite(a);target=land&~known&eligible
    labels,n=ndimage.label(target,STRUCT)
    touch=np.unique(labels[ndimage.binary_dilation(known,STRUCT)&target]);touch=touch[touch>0]
    target &= np.isin(labels,touch); idx=np.full(a.shape,-1,dtype=np.int32);idx[target]=np.arange(target.sum(),dtype=np.int32)
    ys,xs=np.where(target);N=len(ys);b=np.zeros(N);degree=np.zeros(N);rr=[];cc=[]
    for dy,dx in ((-1,0),(1,0),(0,-1),(0,1)):
        yy=ys+dy;xx=xs+dx;inside=(yy>=0)&(yy<a.shape[0])&(xx>=0)&(xx<a.shape[1]);j=np.flatnonzero(inside);Y=yy[j];X=xx[j];i=idx[Y,X];unk=i>=0;known_j=known[Y,X];degree[j[unk|known_j]]+=1;rr.append(j[unk]);cc.append(i[unk]);b[j[known_j]]+=a[Y[known_j],X[known_j]]
    out=np.full(a.shape,np.nan,dtype=np.float32);out[known]=a[known]
    if N:
        mat=sparse.coo_matrix((np.concatenate([degree,*[-np.ones(len(r)) for r in rr]]),(np.concatenate([np.arange(N),*rr]),np.concatenate([np.arange(N),*cc]))),shape=(N,N)).tocsr()
        values=spsolve(mat,b);need(np.isfinite(values).all(),'Solver nonfinite');need(float(np.max(np.abs(mat@values-b)))<1e-6,'Residual');out[target]=values
    return out

def estimate(a,water,building):
    land=~water;known=land&np.isfinite(a);dist=ndimage.distance_transform_edt(~known)*STEP
    out=solve(a,land,(dist<=MAX_OPEN)| (building&(dist<=MAX_BUILDING)))
    p=np.zeros(a.shape,np.uint8);p[known]=1;p[~known&np.isfinite(out)&~building]=2;p[~known&np.isfinite(out)&building]=3;p[water]=4
    need(np.array_equal(out[known],a[known]) and not np.isfinite(out[water]).any(),'Measured/water invariant')
    return out,p,dist

def holdout(a,water,building):
    # Independent large gaps in actual observed open ground; never claim hidden building truth.
    rng=np.random.default_rng(20261215);valid=np.isfinite(a)&~water&~building;results=[]
    for size in (32,64,96,184):
        # Non-overlapping windows with >=99% observed cells, only hide real measured values.
        frac=ndimage.uniform_filter(valid.astype(np.float32),size=size,mode='constant');coords=np.argwhere(frac>.99);rng.shuffle(coords);blocks=[];hidden=np.zeros(a.shape,bool);fake=building.copy()
        for y,x in coords:
            y0=y-size//2;x0=x-size//2;y1=y0+size;x1=x0+size
            if min(y0,x0)<1 or y1>=1000 or x1>=1000 or any(not(y1+10<=Y0 or y0>=Y1+10 or x1+10<=X0 or x0>=X1+10) for Y0,X0,Y1,X1 in blocks):continue
            sl=np.s_[y0:y1,x0:x1];hidden[sl]=valid[sl];fake[sl]=True;blocks.append((y0,x0,y1,x1))
            if len(blocks)==8:break
        if not blocks:results.append({'width_m':size*STEP,'blocks':0,'status':'INCONCLUSIVE'});continue
        tr=a.copy();tr[hidden]=np.nan;pred,_,_=estimate(tr,water,fake);ok=hidden&np.isfinite(pred);err=pred[ok]-a[ok];coverage=float(ok.sum()/hidden.sum());p95=float(np.quantile(np.abs(err),.95));bias=float(err.mean());results.append({'width_m':size*STEP,'blocks':len(blocks),'hidden':int(hidden.sum()),'predicted':int(ok.sum()),'coverage':coverage,'mae_m':float(np.mean(np.abs(err))),'p95_abs_m':p95,'bias_m':bias,'status':'PASS' if len(blocks)>=3 and coverage==1 and p95<=.5 and abs(bias)<=.1 else 'INCONCLUSIVE'})
    return results

def water_proxy(a,water):
    labels,n=ndimage.label(water,STRUCT);surface=np.full(a.shape,np.nan,np.float32);stats=[]
    for i in range(1,n+1):
        m=labels==i;v=a[m&np.isfinite(a)];rec={'component':i,'cells':int(m.sum()),'observations':int(len(v))}
        if len(v)>=4:
            height=float(np.median(v));surface[m]=height;rec.update(proxy_m=height,spread_p10_p90_m=float(np.quantile(v,.9)-np.quantile(v,.1)),status='PROVISIONAL_NOT_WATER_LEVEL')
        else:rec['status']='UNRESOLVED'
        stats.append(rec)
    return surface,stats

def write_raster(out,name,a,profile,nodata):
    p=out/(name+'.tif');pr=dict(profile);pr.update(count=1,dtype=str(a.dtype),nodata=nodata,compress='deflate',tiled=True,blockxsize=256,blockysize=256)
    with rasterio.open(p,'w',**pr) as d:d.write(a,1)
    with rasterio.open(p) as d:need(d.crs.to_epsg()==28992 and d.transform==profile['transform'] and np.array_equal(d.read(1),a,equal_nan=True),'Raster readback')
    return p

def mesh_glb(out,surface,rgb):
    # 2m preview grid, shared vertices; no triangle may use an unresolved sample.
    coords=np.arange(0,501,PREVIEW_STEP,dtype=np.float32);n=len(coords);iy=np.minimum((coords/STEP).astype(int),999);h=surface[np.ix_(iy,iy)];valid=np.isfinite(h);xx,zz=np.meshgrid(coords,coords);pos=np.stack([xx+(BBOX[0]-ORIGIN[0]),np.where(valid,h,0),zz+(ORIGIN[1]-BBOX[3])],axis=-1).astype('<f4').reshape(-1,3)
    uv=np.stack([xx/500,zz/500],axis=-1).astype('<f4').reshape(-1,2)
    k=np.arange(n*n,dtype=np.uint32).reshape(n,n);a=k[:-1,:-1];b=k[:-1,1:];c=k[1:,:-1];d=k[1:,1:];tri=np.stack([a,c,b,b,c,d],axis=-1).reshape(-1,3);tri=tri[valid.ravel()[tri].all(axis=1)]
    used=np.unique(tri);remap=np.full(len(pos),-1,np.int32);remap[used]=np.arange(len(used));pos=pos[used];uv=uv[used];tri=remap[tri].astype('<u4')
    need(np.isfinite(pos).all() and len(tri)>0 and tri.max()<len(pos),'Mesh invalid')
    normals=np.cross(pos[tri[:,1]]-pos[tri[:,0]],pos[tri[:,2]]-pos[tri[:,0]]);need((normals[:,1]>0).all(),'Mesh winding')
    image=io.BytesIO();Image.fromarray(rgb).save(image,format='JPEG',quality=92,subsampling=0);texture=image.getvalue()
    payload=bytearray();views=[]
    for data,target in ((pos.tobytes(),34962),(uv.tobytes(),34962),(tri.tobytes(),34963),(texture,None)):
        while len(payload)%4:payload.append(0)
        v={'buffer':0,'byteOffset':len(payload),'byteLength':len(data)}
        if target:v['target']=target
        views.append(v);payload.extend(data)
    while len(payload)%4:payload.append(0)
    j={'asset':{'version':'2.0','generator':'CC6 terrain R02'},'extensionsUsed':['KHR_materials_unlit'],'scene':0,'scenes':[{'nodes':[0]}],'nodes':[{'mesh':0,'name':'RADION geographic pilot'}],'meshes':[{'primitives':[{'attributes':{'POSITION':0,'TEXCOORD_0':1},'indices':2,'material':0}]}],'materials':[{'name':'Orthophoto diagnostic','pbrMetallicRoughness':{'baseColorTexture':{'index':0},'metallicFactor':0,'roughnessFactor':1},'extensions':{'KHR_materials_unlit':{}}}],'textures':[{'source':0}],'images':[{'bufferView':3,'mimeType':'image/jpeg'}],'buffers':[{'byteLength':len(payload)}],'bufferViews':views,'accessors':[{'bufferView':0,'componentType':5126,'count':len(pos),'type':'VEC3','min':pos.min(axis=0).tolist(),'max':pos.max(axis=0).tolist()},{'bufferView':1,'componentType':5126,'count':len(uv),'type':'VEC2'},{'bufferView':2,'componentType':5125,'count':tri.size,'type':'SCALAR','min':[int(tri.min())],'max':[int(tri.max())]}],'extras':{'rd_origin':ORIGIN,'axes':'RH X east, Y elevation, Z south','bbox_rd':BBOX,'preview_step_m':PREVIEW_STEP,'vertical_provenance':'NAP candidate; not independently verified','water':'provisional observed DTM proxy, not verified water level'}}
    raw=json.dumps(j,separators=(',',':')).encode();raw+=b' '*((-len(raw))%4);glb=struct.pack('<4sII',b'glTF',2,12+8+len(raw)+8+len(payload))+struct.pack('<I4s',len(raw),b'JSON')+raw+struct.pack('<I4s',len(payload),b'BIN\0')+payload
    p=out/'RADION_terrain_preview.glb';p.write_bytes(glb)
    return p,{'vertices':len(pos),'triangles':len(tri),'possible_triangles':2*(n-1)**2,'bounds_local':j['accessors'][0]['min']+j['accessors'][0]['max'],'invalid_sample_vertices':int((~valid).sum()),'texture_px':[rgb.shape[1],rgb.shape[0]],'winding':'PASS','finite_used_vertices':'PASS','mesh_render':'NOT_RUN'}

def main():
    ap=argparse.ArgumentParser();[ap.add_argument('--'+k,type=pathlib.Path,required=True) for k in EXPECTED];ap.add_argument('--out',type=pathlib.Path,required=True);a=ap.parse_args()
    for k,h in EXPECTED.items():need(sha(getattr(a,k))==h,k+' SHA mismatch')
    with rasterio.open(a.dtm) as ds:
        need(ds.shape==(1000,1000) and ds.count==2 and ds.crs.to_epsg()==28992 and tuple(ds.transform)[:6]==(.5,0,116487,0,-.5,484587),'DTM alignment');z,m=ds.read();need(np.array_equal(np.isfinite(z),m==1),'DTM mask');profile=ds.profile.copy()
    with rasterio.open(a.rgb) as ds:
        need(ds.shape==(2000,2000) and ds.count==3 and ds.crs.to_epsg()==28992 and tuple(ds.transform)[:6]==(.25,0,116487,0,-.25,484587),'RGB alignment');rgb=np.moveaxis(ds.read(),0,-1)
    building,br=read_geo(a.pand,'pand',profile['transform']);water,wr=read_geo(a.waterdeel,'waterdeel',profile['transform']);need(not (building&water).any(),'Overlapping masks')
    print('Holdout',flush=True);tests=holdout(z,water,building);print(tests,flush=True)
    ground,provenance,dist=estimate(z,water,building);water_z,wstats=water_proxy(z,water);combined=np.where(water,water_z,ground).astype(np.float32)
    a.out.mkdir(parents=True,exist_ok=False);files=[]
    for name,data,nodata in [('ground_candidate',ground,np.nan),('ground_provenance',provenance,None),('building_mask',building.astype('uint8'),None),('water_mask',water.astype('uint8'),None),('water_preview_proxy',water_z,np.nan)]:files.append(write_raster(a.out,name,data,profile,nodata))
    p,mesh=mesh_glb(a.out,combined,rgb);files.append(p)
    report={'schema':1,'git_parent':REF,'script_sha256':sha(__file__),'environment':{'python':platform.python_version(),'rasterio':rasterio.__version__,'gdal':rasterio.__gdal_version__,'numpy':np.__version__,'scipy':scipy.__version__,'shapely':shapely.__version__},'inputs':EXPECTED,'bbox_rd':BBOX,'rd_origin':ORIGIN,'source_validator':'PASS','bgt':{'pand':br,'waterdeel':wr},'codes':{'0':'unresolved nonwater','1':'measured DTM outside water','2':'inferred open ground','3':'inferred under building','4':'water excluded from ground inference'},'counts':{str(k):int((provenance==k).sum()) for k in range(5)},'water_measured_original_cells':int((water&np.isfinite(z)).sum()),'water_preview_unresolved':int((water&~np.isfinite(water_z)).sum()),'water_components':wstats,'maximum_distance_m':{'open':MAX_OPEN,'building':MAX_BUILDING},'holdout':tests,'holdout_criteria':{'minimum_blocks':3,'p95_abs_m':.5,'abs_bias_m':.1,'coverage':1},'raster_readback':'PASS','mesh':mesh,'outputs':{p.name:{'bytes':p.stat().st_size,'sha256':sha(p)} for p in files},'water_level':'INCONCLUSIVE','vertical_provenance':'INCONCLUSIVE','native':'NOT_RUN','production':'INCONCLUSIVE'}
    (a.out/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps({k:report[k] for k in ('counts','water_preview_unresolved','mesh','holdout')},indent=2),flush=True)
if __name__=='__main__':main()
