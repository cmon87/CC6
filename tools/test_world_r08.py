"""Loopback with real R08 archive, temporary vendor fixtures. No rendering."""
import importlib.util,sys,json,zipfile,threading,hashlib,urllib.request,urllib.error,tempfile,shutil
from pathlib import Path
from unittest.mock import patch
import start_r08
root=Path(__file__).resolve().parents[1]
def main(archive):
    m=json.loads((root/'config/browser_candidate_r08.json').read_text())
    spec=importlib.util.spec_from_file_location('r08',root/m['path']/'serve.py')
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    assert m['files']==mod.code_hashes()
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp);ref='a'*40
        with patch.object(start_r08,'git',lambda op,k:(root/k.split(':')[1]).read_bytes()):
            p=start_r08.stage(ref,base)
            assert p==start_r08.stage(ref,base)
            p.write_bytes(b'changed')
            try:start_r08.stage(ref,base)
            except SystemExit:pass
            else:raise AssertionError('tamper')
            shutil.copyfile(root/m['path']/'serve.py',p)
        mod.ROOT=p.parent;mod.ASSET=archive;mod.EVIDENCE=base/'evidence';mod.ASSET_ROOT=base
        (base/'vendor').mkdir()
        for k in mod.VENDOR:(base/'vendor'/k).write_bytes(k.encode())
        with patch.object(mod.shutil,'disk_usage',return_value=shutil._ntuple_diskusage(0,0,30000000001)):
            try:mod.preflight()
            except ValueError as e:assert 'reserve' in str(e)
            else:raise AssertionError('reserve')
        with patch.object(mod.shutil,'disk_usage',return_value=shutil._ntuple_diskusage(0,0,40000000000)):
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
                req('serve.py',status=404);req('vendor/../serve.py',status=404)
                req('battery',{},403,'https://invalid.example');req('retry',{'file':'../bad'},400)
                reports=[dict(stage='CC6 R08',backend=b,status='INCONCLUSIVE',errors=['fixture']) for b in ('webgpu','webgl2')]
                req('evidence',{'reports':[reports[0]]*2},400)
                result=json.loads(req('evidence',{'reports':reports}))
                with zipfile.ZipFile(mod.EVIDENCE/result['file']) as z:
                    native=json.loads(z.read('native.json'));assert native['reports']==reports and native['git']==ref
                s.shutdown()
    print('PASS staging, resume, tamper, reserve, dependency rejection, health, HTML, archive routes, origin, path, double backend rejection and paired error evidence. Vendor, storage and device fixtures only.')
if __name__=='__main__':main(Path(sys.argv[1]))
