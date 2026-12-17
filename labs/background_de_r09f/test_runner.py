"""Host static test: actual archives, loopback and malformed reports, no browser/GPU."""
import json,pathlib,struct,sys,threading,urllib.request,urllib.error,unittest,tempfile,zipfile
from unittest.mock import patch
import serve as s
class Test(unittest.TestCase):
    def test_assets_and_http(self):
        d,e=map(pathlib.Path,sys.argv[1:3]);s.GIT='0'*40;s.ASSET_BYTES={k:s.C.read_asset(d if k[0]=='d' else e,k) for k in s.ASSETS}
        for k,raw in s.ASSET_BYTES.items():
            n=struct.unpack_from('<I',raw,12)[0];j=json.loads(raw[20:20+n]);self.assertEqual(sum(sum(j['accessors'][p.get('indices',p['attributes']['POSITION'])]['count']//3 for p in m['primitives']) for m in j['meshes']),s.TRI[k.upper()])
        self.assertEqual(s.sha((s.ROOT/'terrain.json').read_bytes()),s.TERRAIN)
        with s.http.server.ThreadingHTTPServer(('127.0.0.1',0),s.Handler) as server:
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start();base='http://127.0.0.1:'+str(server.server_port)
            try:
                for url in ('/','/app.js','/base.js','/style.css','/terrain.json','/health','/da.glb','/db.glb','/ea.glb','/eb.glb'):
                    with urllib.request.urlopen(base+url) as r:
                        data=r.read();self.assertEqual(r.status,200);self.assertIn("default-src 'self'",r.headers['Content-Security-Policy'])
                        if url.endswith('.glb'):self.assertEqual(s.sha(data),s.ASSETS[url[1:-4]][3])
                for path in ('/../AGENTS.md','/not-allowed','/vendor/unknown'):
                    with self.assertRaises(urllib.error.HTTPError):urllib.request.urlopen(base+path)
                req=urllib.request.Request(base+'/record',data=b'{}',headers={'Content-Type':'application/json','Origin':'https://example.invalid'},method='POST')
                with self.assertRaises(urllib.error.HTTPError) as ctx:urllib.request.urlopen(req)
                self.assertEqual(ctx.exception.code,400)
            finally:server.shutdown();t.join()
    def test_download_export(self):
        r=dict(revision=s.REV,backend='webgpu',dimensions=[960,720],quality=s.QUALITY,status='INCONCLUSIVE')
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(s,'DOWNLOAD',pathlib.Path(tmp)),patch.object(s.C,'space'),patch.object(s.C,'battery',return_value={}):
                s.check_download()
                self.assertEqual(list(s.DOWNLOAD.iterdir()),[])
                def rc(*args):
                    if args[0]=='copyto':
                        self.assertEqual(pathlib.Path(args[1]).parent,s.DOWNLOAD)
                        self.assertEqual(args[2],'drive:CC6/evidence/'+pathlib.Path(args[1]).name)
                        return b''
                    if args[0]=='cat':return (s.DOWNLOAD/args[1].rsplit('/',1)[1]).read_bytes()
                    raise AssertionError(args)
                s.GIT='0'*40
                with patch.object(s.C,'rc',side_effect=rc):
                    result=s.record(dict(report=r,frames={}))
                p=pathlib.Path(result['local_path'])
                self.assertEqual(p.parent,s.DOWNLOAD);self.assertEqual(result['backup'],'PASS')
                self.assertEqual(result['sha256'],s.sha(p.read_bytes()))
                with zipfile.ZipFile(p) as z:
                    self.assertIsNone(z.testzip())
                    self.assertEqual(json.loads(z.read('native.json'))['report'],r)
                with patch.object(s.C,'rc',side_effect=OSError('offline')) as failed_rc:
                    failed=s.record(dict(report=r,frames={}))
                self.assertEqual(failed_rc.call_count,2)
                self.assertTrue(pathlib.Path(failed['local_path']).is_file())
                with patch.object(s.C,'rc',side_effect=rc):
                    self.assertEqual(s.upload_proof(pathlib.Path(failed['local_path']))['backup'],'PASS')
                self.assertTrue(failed['backup'].startswith('INCONCLUSIVE'))
                self.assertEqual(len(list(s.DOWNLOAD.glob('*.zip'))),2)
    def test_bad_reports(self):
        for r in [{'backend':'webgl2'},{'revision':s.REV,'backend':'webgpu','dimensions':[960,720],'quality':s.QUALITY,'status':'PASS','version':'9.40.0','secureContext':True,'probe':{'status':'PASS'},'errors':[],'variants':{}}]:
            with self.assertRaises((ValueError,KeyError)):s.validate_report(r,{})
        with self.assertRaises(ValueError):s.parse_frames({'evil':'test'})
if __name__=='__main__':unittest.main(argv=[sys.argv[0]],verbosity=2)
