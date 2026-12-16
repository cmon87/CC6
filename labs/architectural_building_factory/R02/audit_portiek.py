"""Read existing R03B native evidence; does not launch a renderer."""
import argparse, hashlib, io, json, zipfile
from pathlib import Path
import numpy as np
from PIL import Image

MODEL='c78b2126308385f0d2101eed57cca6fc401ae7a79d86fe8013995fd861253bb2'
REGISTER='20de93e3cbf3abf5f2fb87b27962f20de44110163681d6cd3b8e0b68cb39cb8c'
VIEWER='8655a45b49f10b7455b496753ea2e91a7dcfc72629db5fe0f2bb9cdfa46124a4'
VIEWS='front_day rear_day side_day oblique_night rear_night clear_night curtain_night blind_night balcony_night unit_on unit_off'.split()
def sha(data): return hashlib.sha256(data).hexdigest()
def audit(path,backend):
    with zipfile.ZipFile(path) as z:
        names=z.namelist(); expected={'report.json',*[n+'.png' for n in VIEWS]}
        if len(names)!=len(expected) or set(names)!=expected or z.testzip() is not None: raise ValueError('ZIP membership/CRC')
        r=json.loads(z.read('report.json')); ident=r['identity']; imp=r['import']; caps=r['captures']
        hashes={x['name']:x for x in r['pngIntegrity']}
        if len(hashes)!=11 or len(r['pngIntegrity'])!=11 or [x['name'] for x in caps]!=VIEWS: raise ValueError('capture inventory')
        imgs={}; png_hashes={}
        for n in VIEWS:
            name=n+'.png'; b=z.read(name); h=hashes[name]
            with Image.open(io.BytesIO(b)) as im:
                im.load(); a=np.asarray(im.convert('RGB'))
                if im.size!=(1600,900) or h['size']!=[1600,900] or len(b)!=h['bytes'] or sha(b)!=h['sha256'] or a.std()<1: raise ValueError('PNG proof '+name)
            png_hashes[name]=sha(b)
            if n in ('unit_on','unit_off'): imgs[n]=a.astype(np.int16)
        checks={'identity':ident==r['serverIdentity'] and ident['modelSHA256']==MODEL and ident['registerSHA256']==REGISTER and ident['viewerSHA256']==VIEWER and ident['version']==ident['loader']['version']=='9.40.0', 'backend_probe':r['backend']==backend and r['probe']['pixel']==[64,128,191,255], 'import':(imp['triangles'],imp['glass'],imp['rooms'],imp['units'],imp['facadeAlpha'],imp['glassAlpha'])==(35486,299,76,10,1,2) and all(t['ready'] for t in imp['textures']), 'complete':r['captureState']=='COMPLETE' and not r['errors'] and r['visibility']=='visible','controls_reported':r['controllerChecks']>0, 'pngs':True}
        on,off=caps[-2:]; changed=[k for k in on['states'] if on['states'][k]!=off['states'][k]]
        unit=on['view']['unit']; checks['paired_states']=on['view']==off['view'] and on['day']==off['day']==False and changed==[unit] and on['states'][unit]['enabled'] is True and off['states'][unit]['enabled'] is False
        diff=imgs['unit_on']-imgs['unit_off']; checks['visible_response']=bool(np.abs(diff).max()>5 and diff.mean()>0)
        return {'schema':1,'scope':'existing native report and images; no new rendering; no complete visual or cross-facade light isolation acceptance','archive_sha256':sha(Path(path).read_bytes()),'report_sha256':sha(z.read('report.json')),'backend':backend,'reported_status':r['status'],'checks':checks,'png_hashes':png_hashes,'identity':ident,'import':imp,'frameTimes':r['frameTimes'],'load_ms':r['loadMs'],'controller_checks_reported':r['controllerChecks'],'battery_temp_c':[r['nativeStart']['battery']['temperature'],r['nativeEnd']['battery']['temperature']],'paired_response':{'unit':unit,'mean_abs_rgb_8bit':float(np.abs(diff).mean()),'mean_signed_rgb_8bit':float(diff.mean()),'fraction_pixels_max_abs_gt_5':float((np.abs(diff).max(axis=2)>5).mean())},'overall':'INCONCLUSIVE' if all(checks.values()) else 'PROJECT_FAIL'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('archive');p.add_argument('--backend',required=True,choices=['WebGPU','WebGL2']);p.add_argument('--out',type=Path);a=p.parse_args(); r=audit(a.archive,a.backend); s=json.dumps(r,indent=2)+'\n';print(s,end='');
    if a.out:
        with a.out.open('x') as f:f.write(s)
    raise SystemExit(0 if all(r['checks'].values()) else 1)
