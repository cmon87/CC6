"""E proof: 2.5D height cells from already validated footprint/height proxies.
No native rendering or acquisition. Repeatable comparison to exact material grouped reference.
"""
import argparse, io, json, zipfile, hashlib
from pathlib import Path
import numpy as np
from PIL import Image
from osgeo import gdal, ogr, osr
from build_d_hlod_r09f import Writer,load,arr,sha
gdal.UseExceptions();ogr.UseExceptions()
def maps(cpu,archive):
    assert sha(archive.read_bytes())=='a048f9d28ed915100bb02161de98f8398880f93f62a1ad46ac983e6775d6a5c5'
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        m=[z.read(n) for n in ('wall0.png','emission0.png','wall1.png','emission1.png')]
    a=np.asarray(Image.open(cpu/'RGB_reference.tif').convert('RGB'),dtype=np.float32);assert a.shape==(500,200,3)
    gray=a.mean(axis=2,keepdims=True); roof=np.clip((.3*a+.7*gray)*.42+np.array([186,194,204])*.58,0,255).astype('uint8')
    f=io.BytesIO();Image.fromarray(roof).resize((50,125),Image.Resampling.BOX).save(f,format='PNG');return [f.getvalue()]+m
def source_grid(d,b,bbox,origin):
    n,m=400,1000;mem=ogr.GetDriverByName('Memory').CreateDataSource('');srs=osr.SpatialReference();srs.ImportFromEPSG(28992);layer=mem.CreateLayer('r',srs,ogr.wkbPolygon)
    for k in ('roof','base'):layer.CreateField(ogr.FieldDefn(k,ogr.OFTReal))
    for node in sorted(d['nodes'],key=lambda x:x['extras']['height']['roof_y']):
        for prim in d['meshes'][node['mesh']]['primitives']:
            if prim['material']!=0:continue
            pos=arr(d,b,prim['attributes']['POSITION']).astype(float)+node['translation']
            for t in pos.reshape(-1,3,3):
                ring=ogr.Geometry(ogr.wkbLinearRing)
                for x,y,z in list(t)+[t[0]]:ring.AddPoint_2D(x+origin[0],origin[1]-z)
                poly=ogr.Geometry(ogr.wkbPolygon);poly.AddGeometry(ring);f=ogr.Feature(layer.GetLayerDefn());f.SetGeometry(poly)
                for k,field in [('roof','roof_y'),('base','base_y')]:f.SetField(k,node['extras']['height'][field])
                layer.CreateFeature(f)
    ras=gdal.GetDriverByName('MEM').Create('',n,m,2,gdal.GDT_Float32);ras.SetGeoTransform((bbox[0],.5,0,bbox[3],0,-.5));ras.SetProjection(srs.ExportToWkt())
    for i,k in enumerate(('roof','base'),1):
        ras.GetRasterBand(i).Fill(-9999);assert gdal.RasterizeLayer(ras,[i],layer,options=['ATTRIBUTE='+k])==0
    return ras.ReadAsArray()
def cell_grid(roof,base,step,threshold):
    occ=roof!=-9999;s=step*2;m,n=roof.shape;shape=(m//s,s,n//s,s)
    cov=occ.reshape(shape).mean((1,3));sel=cov>=threshold
    top=np.full(sel.shape,np.nan);lo=top.copy()
    for y,x in zip(*np.where(sel)):
        v=occ[y*s:(y+1)*s,x*s:(x+1)*s];r=roof[y*s:(y+1)*s,x*s:(x+1)*s][v];b=base[y*s:(y+1)*s,x*s:(x+1)*s][v]
        lo[y,x]=np.round(np.median(b)*2)/2;top[y,x]=max(lo[y,x]+.5,np.round(np.percentile(r,70)*2)/2)
    expand=np.repeat(np.repeat(sel,s,axis=0),s,axis=1);r2=np.repeat(np.repeat(top,s,axis=0),s,axis=1)
    inter=expand&occ;union=expand|occ;err=np.abs(r2[inter]-roof[inter]);sky=[]
    # Orthogonal skyline per 5m stripe; occupancy/background are retained as a distinct missing measure.
    for a,b in [(roof,r2),(roof.T,r2.T)]:
        for i in range(0,a.shape[1],10):
            orig=a[:,i:i+10];other=b[:,i:i+10];good=orig[orig!=-9999];cand=other[np.isfinite(other)]
            if len(good) and len(cand):sky.append(abs(float(good.max()-cand.max())))
    stats={'step_m':step,'threshold':threshold,'cells':int(sel.sum()),'iou':float(inter.sum()/union.sum()),'area_ratio':float(expand.sum()/occ.sum()),'height_mae_m':float(err.mean()),'height_p95_m':float(np.percentile(err,95)),'skyline_p95_m':float(np.percentile(sky,95))}
    return lo,top,stats
def groups_from_cells(lo,top,step,bbox,origin,offset):
    groups={};rows,cols=top.shape
    def add(pts,mat):
        xyz=np.asarray(pts,float);n=np.cross(xyz[1]-xyz[0],xyz[2]-xyz[0]);n/=np.linalg.norm(n);x,y,z=xyz.T
        uv=np.stack(((x+origin[0]-bbox[0])/200,(bbox[3]-origin[1]+z)/500),1) if mat==0 else np.stack(((x*n[2]-z*n[0])/12,1-y/11.6),1) if mat==1 else np.zeros((3,2))
        groups.setdefault(mat,[]).append(np.column_stack((xyz-offset,np.tile(n,(3,1)),uv)).astype('<f4'))
    def quad(a,b,c,d,mat):add([a,b,c],mat);add([a,c,d],mat)
    x0=bbox[0]-origin[0];z0=origin[1]-bbox[3]
    # Greedy merge contiguous equal-height roofs; no internal vertical faces for same occupied interval.
    used=np.zeros(top.shape,bool)
    for y,x in zip(*np.where(np.isfinite(top))):
        if used[y,x]:continue
        h=top[y,x];ex=x+1
        while ex<cols and not used[y,ex] and top[y,ex]==h:ex+=1
        ey=y+1
        while ey<rows and np.all(~used[ey,x:ex] & (top[ey,x:ex]==h)):ey+=1
        used[y:ey,x:ex]=True
        a=x0+x*step;b=x0+ex*step;c=z0+y*step;d=z0+ey*step
        quad((a,h,c),(a,h,d),(b,h,d),(b,h,c),0)
    for y,x in zip(*np.where(np.isfinite(top))):
        l,h=lo[y,x],top[y,x];a=x0+x*step;b=a+step;c=z0+y*step;d=c+step
        for yy,xx,edge in [(y-1,x,((a,c),(b,c))),(y+1,x,((b,d),(a,d))),(y,x-1,((a,d),(a,c))),(y,x+1,((b,c),(b,d)))]:
            outside=not (0<=yy<rows and 0<=xx<cols);intervals=[(l,h)]
            if not outside and np.isfinite(top[yy,xx]):
                nl,nh=lo[yy,xx],top[yy,xx];intervals=[(l,min(h,nl)),(max(l,nh),h)]
            (u,v),(s,t)=edge
            for low,high in intervals:
                if high>low:quad((u,low,v),(u,high,v),(s,high,t),(s,low,t),3 if outside else 1)
    return groups
def main():
    p=argparse.ArgumentParser();p.add_argument('cpu',type=Path);p.add_argument('archive',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    r=json.loads((a.cpu/'report.json').read_text());bbox=r['bbox_rd'];origin=r['origin_rd'];assert bbox==[113000,484250,113200,484750]
    for n,m in r['outputs'].items():assert sha((a.cpu/n).read_bytes())==m['sha256']
    d,b=load(a.cpu/'C_fixture_buildings.glb');m=maps(a.cpu,a.archive);offset=np.array([(bbox[0]+bbox[2])/2-origin[0],0,origin[1]-(bbox[1]+bbox[3])/2])
    ref=Writer(m);ref.d['asset']['generator']='CC6 E reference R01';groups={}
    for n in d['nodes']:
        for p in d['meshes'][n['mesh']]['primitives']:
            pos=arr(d,b,p['attributes']['POSITION']).astype(float)+n['translation'];norm=arr(d,b,p['attributes']['NORMAL'])
            for xyz,nrm in zip(pos.reshape(-1,3,3),norm.reshape(-1,3,3)):
                x,y,z=xyz.T;nx,ny,nz=nrm[0];rdx=x+origin[0];rdy=origin[1]-z
                cut=any(np.all(np.abs(c-edge)<.001) for c,edge in ((rdx,bbox[0]),(rdx,bbox[2]),(rdy,bbox[1]),(rdy,bbox[3])))
                if ny>.5:mat=0;uv=np.stack(((rdx-bbox[0])/200,(bbox[3]-rdy)/500),1)
                elif ny<-.5 or cut:mat=3;uv=np.zeros((3,2))
                else:mat=1;uv=np.stack(((x*nz-z*nx)/12,1-y/11.6),1)
                groups.setdefault(mat,[]).append(np.column_stack((xyz-offset,nrm,uv)).astype('<f4'))
    ref.add('E_exact_reference',groups,offset,True,{'building_count':r['built_count'],'bbox_rd':bbox})
    roof,base=source_grid(d,b,bbox,origin);tested=[];chosen=None
    # Screening limits for this candidate only (not production acceptance): IoU >= .68,
    # area +/- 20%, p95 roof <= 3m, skyline <= 5m, fewer triangles than reference.
    for step in (20,10,5,4,2):
        lo,top,q=cell_grid(roof,base,step,.5);g=groups_from_cells(lo,top,step,bbox,origin,offset);q['triangles']=sum(len(v) for v in g.values())
        q['screen_pass']=q['iou']>=.68 and .8<=q['area_ratio']<=1.2 and q['height_p95_m']<=3 and q['skyline_p95_m']<=5 and q['triangles']<r['triangles']
        tested.append(q)
        if q['screen_pass'] and chosen is None:chosen=(lo,top,q,g)
    if chosen is None:raise RuntimeError('No coarse candidate meets screen criteria: '+json.dumps(tested))
    lo,top,q,g=chosen;w=Writer(m);w.d['asset']['generator']='CC6 E 2.5D R01';w.add('E_heightfield',g,offset,True,{'step_m':q['step_m'],'bbox_rd':bbox,'cells':q['cells']})
    a.out.mkdir(exist_ok=False,parents=True);ref.write(a.out/'E_reference.glb');w.write(a.out/'E_heightfield.glb')
    np.savez_compressed(a.out/'grids.npz',source_roof=roof,source_base=base,coarse_base=lo,coarse_roof=top)
    (a.out/'report.json').write_text(json.dumps({'bbox_rd':bbox,'origin_rd':origin,'source_triangles':r['triangles'],'source_candidates':r['bbox_candidates'],'built_reference':r['built_count'],'skipped':r['skipped'],'roof_pixels':int((roof!=-9999).sum()),'screening':tested,'selected':q,'texture_sha256':[sha(x) for x in m],'reference':{'sha256':sha((a.out/'E_reference.glb').read_bytes())},'heightfield':{'sha256':sha((a.out/'E_heightfield.glb').read_bytes())},'limitations':'Single roof/base height per occupied cell, no billboard; screening versus provisional reference only, NAP/terrain joins/visual/performance and whole E coverage open.'},indent=2)+'\n')
if __name__=='__main__':main()
