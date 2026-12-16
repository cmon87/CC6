"""Loopback with real R08B archive, temporary vendor fixtures. No rendering."""
import importlib.util,sys,json,zipfile,threading,hashlib,urllib.request,urllib.error,tempfile,shutil
from pathlib import Path
from unittest.mock import patch
import start_r08b
root=Path(__file__).resolve().parents[1]
def main(archive):
    m=json.loads((root/'config/browser_candidate_r08b.json').read_text())
    spec=importlib.util.spec_from_file_location('r08b',root/m['path']/'serve.py')
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    assert m['files']==mod.code_hashes()
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp);ref='a'*40
        with patch.object(start_r08b,'git',lambda op,k:(root/k.split(':')[1]).read_bytes()):
            p=start_r08b.stage(ref,base)
            assert p==start_r08b.stage(ref,base)
            p.write_bytes(b'changed')
            try:start_r08b.stage(ref,base)
            except SystemExit:pass
            else:raise AssertionError('tamper')
            shutil.copyfile(root/m['path']/'serve.py',p)
        mod.ROOT=p.parent;mod.ASSET=archive;mod.EXTRA=Path(sys.argv[2]);mod.EVIDENCE=base/'evidence';mod.ASSET_ROOT=base
        (base/'vendor').mkdir()
        for k in mod.VENDOR:(base/'vendor'/k).write_bytes(k.encode())
        with patch.object(mod.shutil,'disk_usage',return_value=shutil._ntuple_diskusage(0,0,30000000001)):
            try:mod.preflight()
            except ValueError as e:assert 'reserve' in str(e)
            else:raise AssertionError('reserve')
        with patch.object(mod.shutil,'disk_usage',return_value=shutil._ntuple_diskusage(0,0,40000000000)):
            extra=mod.EXTRA
            mod.EXTRA=base/'overlay.zip'
            def fixture(*args):
                assert args[0]=='copyto' and args[1]=='drive:CC6/evidence/overlay.zip'
                shutil.copyfile(extra,args[2])
            with patch.object(mod,'rc',fixture):mod.restore()
            with patch.object(mod,'rc',side_effect=AssertionError('unexpected transfer')):mod.restore()
            mod.EXTRA.write_bytes(b'changed')
            try:mod.restore()
            except ValueError:assert mod.EXTRA.read_bytes()==b'changed'
            else:raise AssertionError('changed overlay accepted')
            mod.EXTRA=extra
            try:mod.preflight()
            except ValueError as e:assert 'dependency' in str(e)
            else:raise AssertionError('vendor')
            mod.VENDOR={n:mod.sha(base/'vendor'/n) for n in mod.VENDOR};mod.preflight()
            mod.backup_files=lambda f:'NOT_RUN';mod.battery=mod.sensors=lambda:{'status':'NOT_RUN'}
            with mod.http.server.ThreadingHTTPServer(('127.0.0.1',0),mod.Handler) as s:
                threading.Thread(target=s.serve_forever,daemon=True).start()
                host='http://127.0.0.1:'+str(s.server_port)
                def req(path,obj=None,status=200,origin=host):
                    try:
                        with urllib.request.urlopen(urllib.request.Request(host+'/'+path,None if obj is None else json.dumps(obj).encode(),{'Origin':origin,'Content-Type':'application/json'}),timeout=10) as r:
                            assert r.status==status;return r.read()
                    except urllib.error.HTTPError as e:assert e.code==status
                assert json.loads(req('health'))['code_sha256']==m['files']
                assert req('')==(root/m['path']/'index.html').read_bytes()
                meta=json.loads(req('world.json'))
                for n,a in meta['files'].items():assert hashlib.sha256(req(n)).hexdigest()==a['sha256']
                assert meta['overlay']==mod.OVERLAY
                for n,h in mod.MEMBERS.items():assert hashlib.sha256(req(n)).hexdigest()==h
                req('serve.py',status=404);req('vendor/../serve.py',status=404)
                req('battery',{},403,'https://invalid.example');req('retry',{'file':'../bad'},400)
                reports=[dict(stage='CC6 R08B',backend=b,status='INCONCLUSIVE',errors=['fixture']) for b in ('webgpu','webgl2')]
                req('evidence',{'reports':[reports[0]]*2},400)
                result=json.loads(req('evidence',{'reports':reports}))
                with zipfile.ZipFile(mod.EVIDENCE/result['file']) as z:
                    native=json.loads(z.read('native.json'));assert native['reports']==reports and native['git']==ref
                ids='high reveal low circle louwes groen spots'.split()
                # Only test the transport envelope. Deliberately no GPU claims.
                frames={i:'data:image/jpeg;base64,/9j/2Q==' for i in ids}
                sample=dict(stage='CC6 R08B',backend='webgpu',asset=mod.DIGEST,overlay=mod.OVERLAY,
                    meshes=meta['triangles'],version=mod.VERSION,status='PASS',primitive_probe={'visible':'PASS'},
                    overlay_geometry={'counts':{'spot':226},'placed':{'fixture':40657}},frames=frames,
                    views={i:dict(vegetation={'near':1},inFrame={'Overspanning':1,'Grondspot':1}) for i in ids})
                req('evidence',{'reports':[dict(sample,overlay='stale')]},400)
                req('evidence',{'reports':[dict(sample,frames={})]},400)
                result=json.loads(req('evidence',{'reports':[sample,dict(sample,backend='webgl2')]}))
                with zipfile.ZipFile(mod.EVIDENCE/result['file']) as z:
                    assert len(z.namelist())==15 and json.loads(z.read('native.json'))['overlay']==mod.OVERLAY
                mod.backup_files=lambda files:'PASS'
                saved=json.loads(req('evidence',{'reports':[sample]}))
                assert saved['backup']=='PASS' and not (mod.EVIDENCE/saved['file']).exists()
                mod.backup_files=lambda files:'INCONCLUSIVE'
                queued=json.loads(req('evidence',{'reports':[sample]}))
                assert (mod.EVIDENCE/queued['file']).exists()
                mod.backup_files=lambda files:'PASS'
                req('retry',{'file':queued['file']})
                assert not (mod.EVIDENCE/queued['file']).exists()
                s.shutdown()
    print('PASS staging, resume, tamper, reserve, dependency rejection, health, HTML, archive routes, origin, path, double backend rejection and paired error evidence. Vendor, storage and device fixtures only.')
if __name__=='__main__':main(Path(sys.argv[1]))
