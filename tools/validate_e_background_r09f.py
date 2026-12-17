"""Serialized E proof: source reference geometry, reconstructed heightfield roofs, exposed wall orientation and metrics."""
import argparse, json, hashlib, tempfile, shutil
from pathlib import Path
import numpy as np
from osgeo import gdal, ogr, osr
from validate_d_hlod_r09f import decode, geometry_sorted
gdal.UseExceptions();ogr.UseExceptions()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def compare(cpu,folder):
    r=json.loads((folder/'report.json').read_text());source=json.loads((cpu/'report.json').read_text())
    c,cg,ci,_,cm=decode(cpu/'C_fixture_buildings.glb')
    a,ag,ai,at,am=decode(folder/'E_reference.glb');b,bg,bi,bt,bm=decode(folder/'E_heightfield.glb')
    assert sha(folder/'E_reference.glb')==r['reference']['sha256'] and sha(folder/'E_heightfield.glb')==r['heightfield']['sha256']
    assert a['materials']==b['materials'] and a['textures']==b['textures'] and at==bt==r['texture_sha256']
    assert cm['triangles']==am['triangles']==r['source_triangles'] and bm['triangles']==r['selected']['triangles']<am['triangles']
    assert am['nodes']==bm['nodes']==1 and bm['bytes']<am['bytes']
    u,v=geometry_sorted(cg),geometry_sorted(ag)
    if not np.allclose(u,v,rtol=0,atol=.0002):
        def sort(x):return x[np.lexsort(np.round(x,2).T[::-1])]
        u,v=sort(u),sort(v)
    err=float(np.max(np.abs(u-v)));assert err<.0002,(err,)
    with np.load(folder/'grids.npz',allow_pickle=False) as g:
        roof,base,lo,top=(g[k] for k in ('source_roof','source_base','coarse_base','coarse_roof'))
    assert roof.shape==base.shape==(1000,400) and lo.shape==top.shape
    valid=roof!=-9999;sel=np.isfinite(top);assert np.array_equal(valid,base!=-9999) and np.array_equal(sel,np.isfinite(lo)) and np.all(top[sel]>lo[sel])
    q=r['selected'];step=q['step_m'];s=step*2;assert sel.shape==(500//step,200//step)
    assert np.array_equal(sel,valid.reshape(sel.shape[0],s,sel.shape[1],s).mean((1,3))>=q['threshold'])
    expand=np.repeat(np.repeat(sel,s,axis=0),s,axis=1);r2=np.repeat(np.repeat(top,s,axis=0),s,axis=1);i=valid&expand
    assert np.isclose(i.sum()/(valid|expand).sum(),q['iou']) and np.isclose(expand.sum()/valid.sum(),q['area_ratio']) and np.isclose(np.percentile(np.abs(r2[i]-roof[i]),95),q['height_p95_m'])
    assert int(sel.sum())==q['cells'] and int(valid.sum())==r['roof_pixels']
    # Independently rasterize serialized roof triangles at coarse cell centers.
    bbox=r['bbox_rd'];o=r['origin_rd'];mem=ogr.GetDriverByName('Memory').CreateDataSource('');srs=osr.SpatialReference();srs.ImportFromEPSG(28992);layer=mem.CreateLayer('r',srs,ogr.wkbPolygon);layer.CreateField(ogr.FieldDefn('height',ogr.OFTReal))
    roof_tri=bg[0][:,:3].reshape(-1,3,3);area=0
    for t in roof_tri:
        assert np.ptp(t[:,1])<1e-5
        a1=np.cross(t[1]-t[0],t[2]-t[0])[1]/2;assert a1>0;area+=a1
        ring=ogr.Geometry(ogr.wkbLinearRing)
        for x,y,z in list(t)+[t[0]]:ring.AddPoint_2D(x+o[0],o[1]-z)
        poly=ogr.Geometry(ogr.wkbPolygon);poly.AddGeometry(ring);f=ogr.Feature(layer.GetLayerDefn());f.SetGeometry(poly);f.SetField('height',float(t[0,1]));layer.CreateFeature(f)
    ras=gdal.GetDriverByName('MEM').Create('',sel.shape[1],sel.shape[0],1,gdal.GDT_Float32);ras.SetGeoTransform((bbox[0],step,0,bbox[3],0,-step));ras.SetProjection(srs.ExportToWkt());ras.GetRasterBand(1).Fill(-9999);assert gdal.RasterizeLayer(ras,[1],layer,options=['ATTRIBUTE=height'])==0
    z=ras.ReadAsArray();assert np.array_equal(z!=-9999,sel) and np.allclose(z[sel],top[sel],rtol=0,atol=1e-5);assert abs(area-int(sel.sum())*step**2)<.01
    def inside(p):
        x,y,z=p;ix=int(np.floor((x+o[0]-bbox[0])/step));iy=int(np.floor((z-o[1]+bbox[3])/step))
        return 0<=iy<sel.shape[0] and 0<=ix<sel.shape[1] and sel[iy,ix] and lo[iy,ix]<y<top[iy,ix]
    nwall=0
    for m in set(bg)-{0}:
        for t in bg[m].reshape(-1,3,8):
            centroid=t[:,:3].mean(0);normal=t[0,3:6];assert abs(normal[1])<1e-5
            assert inside(centroid-normal*.01) and not inside(centroid+normal*.01),(centroid,normal)
            nwall+=1
    return {'status':'PASS','baseline':am,'heightfield':bm,'reference_geometry_error_m':err,'roof_area_m2':area,'exposed_wall_triangles':nwall,'metrics_recomputed':'PASS footprint IoU/area/height p95 and serialized roof occupancy','texture_equality':'PASS 5/5','limitations':r['limitations']}
def negative(cpu,folder):
    with tempfile.TemporaryDirectory() as work:
        p=Path(work)
        for n in ('E_reference.glb','E_heightfield.glb','report.json'):shutil.copy(folder/n,p)
        with np.load(folder/'grids.npz',allow_pickle=False) as f:d={k:f[k] for k in f.files}
        i=tuple(np.argwhere(np.isfinite(d['coarse_roof']))[0]);d['coarse_roof'][i]+=3;np.savez_compressed(p/'grids.npz',**d)
        try:compare(cpu,p)
        except AssertionError:return 'PASS altered grid rejected'
        raise RuntimeError('corrupted grid accepted')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('cpu',type=Path);p.add_argument('folder',type=Path);p.add_argument('--self-test',action='store_true');a=p.parse_args();v=compare(a.cpu,a.folder)
    if a.self_test:v['negative_test']=negative(a.cpu,a.folder)
    print(json.dumps(v,indent=2))
