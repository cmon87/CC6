"""Private C-sector CPU candidate: exact BGT cuts, measured height proxies, GLB.
Requires GDAL Python, NumPy and GEOS >= 3.10. No network, no runtime edits.
"""
import argparse, ctypes as C, ctypes.util, gzip, hashlib, json, math, struct
from pathlib import Path
from osgeo import gdal, ogr, osr
import numpy as np
gdal.UseExceptions()
ogr.UseExceptions()

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''): h.update(b)
    return h.hexdigest()

def active(p):
    return p['eind_registratie'] is None and p['termination_date'] is None and p['status']=='bestaand' and p['plus_status'] in (None,'bestaand')

def polys(g):
    if g is None or g.IsEmpty(): return
    if g.GetGeometryName()=='POLYGON':yield g
    elif g.GetGeometryName() in ('MULTIPOLYGON','GEOMETRYCOLLECTION'):
        for i in range(g.GetGeometryCount()):yield from polys(g.GetGeometryRef(i))

def box(b):
    r=ogr.Geometry(ogr.wkbLinearRing)
    for x,y in [(b[0],b[1]),(b[2],b[1]),(b[2],b[3]),(b[0],b[3]),(b[0],b[1])]:r.AddPoint_2D(x,y)
    p=ogr.Geometry(ogr.wkbPolygon);p.AddGeometry(r);return p

def overlap(env,b):
    return env[0]<b[2] and env[1]>b[0] and env[2]<b[3] and env[3]>b[1]

def load_features(path):
    v=json.load(gzip.open(path,'rt'))
    result={}
    for f in v['features']:
        p=f['properties']
        if not active(p):continue
        k=p['lokaal_id']
        if k in result:raise ValueError('duplicate current ID '+k)
        result[k]=ogr.CreateGeometryFromJson(json.dumps(f['geometry']))
    if set(result)!=set(v['active_ids']):raise ValueError('Current ID mismatch')
    return result

class GEOSCDT:
    def __init__(self):
        self.lib=C.CDLL(ctypes.util.find_library('geos_c'))
        p=C.c_void_p;s=C.c_size_t
        self.bind('GEOS_init_r',[],p);self.bind('GEOS_finish_r',[p],None)
        self.bind('GEOSGeomFromWKB_buf_r',[p,p,s],p)
        self.bind('GEOSConstrainedDelaunayTriangulation_r',[p,p],p)
        self.bind('GEOSGeomToWKB_buf_r',[p,p,C.POINTER(s)],p)
        self.bind('GEOSGeom_destroy_r',[p,p],None);self.bind('GEOSFree_r',[p,p],None)
        self.ctx=self.lib.GEOS_init_r()
        if not self.ctx:raise RuntimeError('GEOS init failed')
    def bind(self,n,args,ret):
        f=getattr(self.lib,n);f.argtypes=args;f.restype=ret
    def triangulate(self,poly):
        raw=bytes(poly.ExportToWkb());buf=C.create_string_buffer(raw);g=t=w=None
        try:
            g=self.lib.GEOSGeomFromWKB_buf_r(self.ctx,buf,len(raw))
            if not g:raise RuntimeError('GEOS polygon input failed')
            t=self.lib.GEOSConstrainedDelaunayTriangulation_r(self.ctx,g)
            if not t:raise RuntimeError('GEOS constrained triangulation failed')
            n=C.c_size_t();w=self.lib.GEOSGeomToWKB_buf_r(self.ctx,t,C.byref(n))
            if not w:raise RuntimeError('GEOS WKB output failed')
            out=ogr.CreateGeometryFromWkb(C.string_at(w,n.value))
            tri=[]
            for x in polys(out):
                ring=x.GetGeometryRef(0);v=[ring.GetPoint(i)[:2] for i in range(ring.GetPointCount()-1)]
                if len(v)!=3 or x.GetGeometryCount()!=1:raise RuntimeError('Nontriangle output')
                tri.append(v)
            area=sum(abs(signed(v)) for v in tri)
            if not tri or abs(area-poly.GetArea())>max(1e-5,poly.GetArea()*1e-7):raise RuntimeError('Roof triangle area mismatch')
            return tri
        finally:
            if w:self.lib.GEOSFree_r(self.ctx,w)
            if t:self.lib.GEOSGeom_destroy_r(self.ctx,t)
            if g:self.lib.GEOSGeom_destroy_r(self.ctx,g)
    def close(self):self.lib.GEOS_finish_r(self.ctx)

def signed(v):
    x0,y0=v[0]
    return .5*sum((v[i][0]-x0)*(v[(i+1)%len(v)][1]-y0)-(v[(i+1)%len(v)][0]-x0)*(v[i][1]-y0) for i in range(len(v)))

def raster_span(ds,b):
    gt=ds.GetGeoTransform();px=gt[1]
    if abs(px-.5)>1e-9 or gt[5]!=-px or gt[2]!=0 or gt[4]!=0:raise ValueError('Unexpected height raster grid')
    x0=max(0,math.floor((b[0]-gt[0])/px));x1=min(ds.RasterXSize,math.ceil((b[2]-gt[0])/px))
    y0=max(0,math.floor((gt[3]-b[3])/px));y1=min(ds.RasterYSize,math.ceil((gt[3]-b[1])/px))
    return x0,y0,x1-x0,y1-y0

def local_gt(ds,w):
    x,y,_,_=w;g=ds.GetGeoTransform();return (g[0]+x*g[1],g[1],0,g[3]+y*g[5],0,g[5])

def mask(geoms,gt,w,h,wkt):
    ds=gdal.GetDriverByName('MEM').Create('',w,h,1,gdal.GDT_Byte);ds.SetGeoTransform(gt);ds.SetProjection(wkt)
    v=ogr.GetDriverByName('Memory').CreateDataSource('');srs=osr.SpatialReference();srs.ImportFromWkt(wkt);srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER);layer=v.CreateLayer('mask',srs=srs,geom_type=ogr.wkbUnknown)
    for g in geoms:
        f=ogr.Feature(layer.GetLayerDefn());f.SetGeometry(g);layer.CreateFeature(f)
    if gdal.RasterizeLayer(ds,[1],layer,burn_values=[1])!=0:raise RuntimeError('Rasterize failed')
    return ds.ReadAsArray().astype(bool)

def raster(ds,w):
    x,y,n,m=w
    a=ds.GetRasterBand(1).ReadAsArray(x,y,n,m)
    b=ds.GetRasterBand(2).ReadAsArray(x,y,n,m)
    valid=np.isfinite(a)&np.isfinite(b)&(b==1)
    if np.any(np.isfinite(a)!=valid):raise RuntimeError('Unexpected value/mask semantics')
    return a,valid

def height(g,dtm,dsm,all_geoms):
    e=g.GetEnvelope();pad=12
    b=[e[0]-pad,e[2]-pad,e[1]+pad,e[3]+pad];w=raster_span(dtm,b)
    if min(w[2:])<=0:return None,'height_window_empty'
    gt=local_gt(dtm,w);wkt=dtm.GetProjection();n,m=w[2:]
    ground,gv=raster(dtm,w);roof,rv=raster(dsm,w)
    nearby=[x for x in all_geoms if overlap(x.GetEnvelope(),b)]
    if any(not x.IsValid() for x in nearby):return None,'invalid_ground_mask_geometry'
    blocked=mask(nearby,gt,n,m,wkt)
    inside=mask([g],gt,n,m,wkt)
    inner=g.Buffer(-.45)
    core=mask([inner],gt,n,m,wkt) if not inner.IsEmpty() and inner.GetArea()>1 else inside
    if core.sum()<4:core=inside
    roofv=roof[rv&core];need=int(core.sum())
    if len(roofv)<4 or len(roofv)<.5*need:return None,'insufficient_valid_roof_samples'
    groundv=None;radius=None
    for radius in (3,6,12):
        region=mask([g.Buffer(radius)],gt,n,m,wkt)
        groundv=ground[gv&region&~blocked&~inside]
        if len(groundv)>=8:break
    if len(groundv)<8:return None,'insufficient_valid_ground_samples'
    lo=float(np.median(groundv));hi=float(np.percentile(roofv,70));h=hi-lo
    if not 1.5<=h<=80:return None,'relative_height_outside_candidate_range'
    return {'base_y':round(lo,6),'roof_y':round(hi,6),'relative_height_m':round(h,6),
            'ground_samples':len(groundv),'ground_radius_m':radius,'roof_samples':len(roofv),
            'roof_sample_fraction':round(len(roofv)/need,5),
            'ground_p10_p90':[float(np.percentile(groundv,p)) for p in (10,90)],
            'roof_p10_p90':[float(np.percentile(roofv,p)) for p in (10,90)],
            'height_method':'median valid DTM outside all active building/water footprints; p70 valid DSM interior; absolute vertical CRS unconfirmed'},None

class GLB:
    def __init__(self):
        self.doc={'asset':{'version':'2.0','generator':'CC6 R09F CPU footprint fixture'},'scene':0,'scenes':[{'nodes':[]}],'nodes':[],'meshes':[],'materials':[
            {'name':'CC6 provisional roof','pbrMetallicRoughness':{'baseColorFactor':[.48,.5,.55,1],'metallicFactor':0,'roughnessFactor':.9}},
            {'name':'CC6 provisional facade','pbrMetallicRoughness':{'baseColorFactor':[.32,.30,.28,1],'metallicFactor':0,'roughnessFactor':.85}}],'accessors':[],'bufferViews':[]}
        self.buf=bytearray()
    def accessor(self,a,target=34962):
        v=np.asarray(a,dtype='<f4');n=len(v);assert v.shape==(n,3) and np.isfinite(v).all()
        while len(self.buf)%4:self.buf.append(0)
        i=len(self.doc['bufferViews']);self.doc['bufferViews'].append({'buffer':0,'byteOffset':len(self.buf),'byteLength':v.nbytes,'target':target});self.buf.extend(v.tobytes())
        j=len(self.doc['accessors']);self.doc['accessors'].append({'bufferView':i,'componentType':5126,'count':n,'type':'VEC3','min':v.min(0).tolist(),'max':v.max(0).tolist()});return j
    def add(self,k,groups,meta):
        prim=[]
        all_points=np.asarray([pt for ts in groups.values() for tri in ts for pt in tri],dtype=np.float64)
        translation=np.round((all_points.min(0)+all_points.max(0))/2,0)
        for mat,triangles in groups.items():
            if not triangles:continue
            a=np.asarray(triangles,dtype=np.float64).reshape(-1,3,3)-translation
            normals=np.cross(a[:,1]-a[:,0],a[:,2]-a[:,0]);length=np.linalg.norm(normals,axis=1)
            if (length<1e-8).any():raise ValueError('Degenerate triangle '+k)
            normals=np.repeat(normals/length[:,None],3,axis=0)
            prim.append({'attributes':{'POSITION':self.accessor(a.reshape(-1,3)),'NORMAL':self.accessor(normals)},'material':mat,'mode':4})
        i=len(self.doc['meshes']);self.doc['meshes'].append({'name':k,'primitives':prim})
        n=len(self.doc['nodes']);self.doc['nodes'].append({'name':k,'mesh':i,'translation':translation.tolist(),'extras':meta});self.doc['scenes'][0]['nodes'].append(n)
    def write(self,path):
        self.doc['buffers']=[{'byteLength':len(self.buf)}]
        raw=json.dumps(self.doc,separators=(',',':'),allow_nan=False).encode()
        raw+=b' '*((-len(raw))%4);self.buf.extend(b'\0'*((-len(self.buf))%4))
        with path.open('xb') as f:
            f.write(struct.pack('<4sII',b'glTF',2,12+8+len(raw)+8+len(self.buf)))
            f.write(struct.pack('<I4s',len(raw),b'JSON'));f.write(raw)
            f.write(struct.pack('<I4s',len(self.buf),b'BIN\0'));f.write(self.buf)

def ringpoints(r,ccw):
    a=[r.GetPoint(i)[:2] for i in range(r.GetPointCount()-1)]
    if (signed(a)>0)!=ccw:a.reverse()
    return a

def geometry(poly,ht,origin,cdt,b):
    result={0:[],1:[]};base=ht['base_y'];roof=ht['roof_y'];cuts=0;area=0
    def pt(xy,y):return (xy[0]-origin[0],y,origin[1]-xy[1])
    for p in polys(poly):
        for v in cdt.triangulate(p):
            if signed(v)<0:v.reverse()
            result[0].append([pt(x,roof) for x in v]);result[1].append([pt(x,base) for x in reversed(v)])
            area+=abs(signed(v))
        for i in range(p.GetGeometryCount()):
            xy=ringpoints(p.GetGeometryRef(i),i==0)
            for a,c in zip(xy,xy[1:]+xy[:1]):
                if math.dist(a,c)<1e-8:continue
                if any(abs(a[j]-edge)<1e-6 and abs(c[j]-edge)<1e-6 for j,edge in ((0,b[0]),(0,b[2]),(1,b[1]),(1,b[3]))):cuts+=1
                result[1]+=[[pt(a,base),pt(c,base),pt(c,roof)],[pt(a,base),pt(c,roof),pt(a,roof)]]
    if abs(area-poly.GetArea())>max(1e-5,poly.GetArea()*1e-7):raise ValueError('Total roof area mismatch')
    return result,cuts,area

def watertight(groups):
    edges={}
    for tri in [t for ts in groups.values() for t in ts]:
        a=[tuple(round(v,6) for v in p) for p in tri]
        for x,y in zip(a,a[1:]+a[:1]):
            k=tuple(sorted((x,y)));edges.setdefault(k,[0,0]);edges[k][0]+=1;edges[k][1]+=1 if x<y else -1
    return sum(1 for n,s in edges.values() if n!=2 or s!=0)

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--manifest',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    c=json.loads(a.manifest.read_text());a.out.mkdir(parents=True,exist_ok=False)
    files={}
    for x in c['required_inputs']:
        f=a.root/x['local_path']
        if f.stat().st_size!=x['size'] or sha(f)!=x['sha256']:raise RuntimeError('Source mismatch '+x['kind'])
        files[x['kind']]=f
    b=c['bbox_rd'];origin=c['origin_rd'];boundary=box(b)
    buildings=load_features(files['pand']);water=load_features(files['waterdeel'])
    dtm=gdal.Open(str(files['DTM']));dsm=gdal.Open(str(files['DSM']))
    if dtm.GetGeoTransform()!=dsm.GetGeoTransform() or dtm.GetProjection()!=dsm.GetProjection():raise RuntimeError('DTM DSM mismatch')
    all_geoms=list(buildings.values())+list(water.values())
    selected={k:g for k,g in buildings.items() if overlap(g.GetEnvelope(),b)}
    cdt=GEOSCDT();glb=GLB();rows=[];skipped=[]
    try:
        for k,g in sorted(selected.items()):
            if not g.IsValid():skipped.append({'id':k,'reason':'invalid_source_geometry'});continue
            clipped=g.Intersection(boundary)
            if clipped.IsEmpty() or clipped.GetArea()<1e-6:skipped.append({'id':k,'reason':'bbox_only_no_area'});continue
            if not clipped.IsValid():skipped.append({'id':k,'reason':'invalid_clipped_geometry'});continue
            h,why=height(g,dtm,dsm,all_geoms)
            if h is None:skipped.append({'id':k,'reason':why,'clipped_area_m2':clipped.GetArea()});continue
            groups,cuts,area=geometry(clipped,h,origin,cdt,b)
            bad=watertight(groups)
            if bad:skipped.append({'id':k,'reason':'nonmanifold_edge','bad_edges':bad,'clipped_area_m2':area});continue
            meta={'bgt_id':k,'source_area_m2':g.GetArea(),'clipped_area_m2':area,'cut_boundary_edges':cuts,'height':h,
                  'triangle_count':sum(len(v) for v in groups.values())}
            glb.add(k,groups,meta);rows.append(meta)
    finally:cdt.close()
    if not rows:raise RuntimeError('No valid building candidates')
    glb.write(a.out/'C_fixture_buildings.glb')
    # GeoTIFF source crops, preserving pixel grids/nodata for next offline Blender step.
    for kind in ('RGB','DTM','DSM'):
        dst=a.out/(kind+'_reference.tif')
        ds=gdal.Translate(str(dst),str(files[kind]),format='GTiff',projWin=[b[0],b[3],b[2],b[1]],creationOptions=['COMPRESS=DEFLATE'])
        if ds is None:raise RuntimeError('Raster crop failed: '+kind)
        ds=None
    info={'revision':'R09F C fixture CPU R01','scope':'Private candidate; no production/runtime or Blender render',
          'bbox_rd':b,'origin_rd':origin,'axes':'RH X east, Y source vertical (NAP unresolved), Z south','source_hashes':{k:sha(v) for k,v in files.items()},
          'gdal':gdal.VersionInfo(),'geos':[ogr.GetGEOSVersionMajor(),ogr.GetGEOSVersionMinor(),ogr.GetGEOSVersionMicro()],
          'bbox_candidates':len(selected),'built_count':len(rows),'skipped_count':len(skipped),'triangles':sum(v['triangle_count'] for v in rows),
          'cut_boundary_edges':sum(v['cut_boundary_edges'] for v in rows),'skipped':skipped,'buildings':rows,
          'criteria':{'source_hashes':'PASS','clipped_geometry_and_roof_area':'PASS for emitted meshes','closed_manifold_edge_counts':'PASS for emitted meshes','ground_contact':'INCONCLUSIVE absolute alignment with R08 terrain and reference not validated','roof_height':'INCONCLUSIVE DSM p70 proxy, no 3DBAG or physical ground truth','seams':'INCONCLUSIVE artificial boundary walls for isolated fixture must be reconciled before adjacent tile integration',
                      'coverage':'INCONCLUSIVE if any source buildings omitted or uncertain','native_blender':'NOT_RUN','native_webgpu':'NOT_RUN','visual':'NOT_RUN'}}
    info['outputs']={p.name:{'bytes':p.stat().st_size,'sha256':sha(p)} for p in a.out.iterdir() if p.is_file()}
    (a.out/'report.json').write_text(json.dumps(info,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:info[k] for k in ('bbox_candidates','built_count','skipped_count','triangles','cut_boundary_edges','skipped','outputs','criteria')},indent=2))
if __name__=='__main__':main()
