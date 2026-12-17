"""Non-rendering asset and loopback tests."""
import json,pathlib,struct,sys,threading,urllib.request,urllib.error,unittest
import serve
class Test(unittest.TestCase):
    def test_assets_and_terrain(self):
        for k,p in zip('ab',sys.argv[1:3]):
            raw=serve.read_asset(pathlib.Path(p),k)
            n=struct.unpack_from('<I',raw,12)[0];j=json.loads(raw[20:20+n])
            self.assertEqual(len(j['nodes']),118)
            self.assertEqual(sum(sum(j['accessors'][p.get('indices',p['attributes']['POSITION'])]['count']//3 for p in m['primitives']) for m in j['meshes']),22556)
        grid=json.loads((serve.ROOT/'terrain.json').read_text())
        self.assertEqual(serve.sha((serve.ROOT/'terrain.json').read_bytes()),serve.TERRAIN)
        self.assertEqual(len(grid['rows']),50);self.assertEqual(sum(v is None for r in grid['rows'] for v in r),412)
    def test_bad_reports(self):
        for bad in [{'backend':'webgl2'}, {'backend':'webgpu','revision':'R09F_C_AB_R01','dimensions':[960,720],'status':'PASS','version':'9.40.0','secureContext':True,'probe':{'status':'PASS'},'errors':[],'variants':{}}]:
            with self.assertRaises((ValueError,KeyError)):serve.validate_report(bad,{})
        with self.assertRaises(ValueError):serve.parse_frames({'evil':'test'})
        with self.assertRaises(ValueError):serve.parse_frames({'A_high':'data:image/png;base64,AAAA'})
    def test_http(self):
        serve.GIT='0'*40;serve.ASSET_BYTES={k:serve.read_asset(pathlib.Path(p),k) for k,p in zip('ab',sys.argv[1:3])}
        with serve.http.server.ThreadingHTTPServer(('127.0.0.1',0),serve.Handler) as s:
            t=threading.Thread(target=s.serve_forever,daemon=True);t.start();base='http://127.0.0.1:'+str(s.server_port)
            try:
                for url in ('/','/app.js','/terrain.json','/health','/a.glb','/b.glb'):
                    with urllib.request.urlopen(base+url) as r:
                        data=r.read();self.assertEqual(r.status,200);self.assertIn("default-src 'self'",r.headers['Content-Security-Policy'])
                        if url.endswith('.glb'):self.assertEqual(serve.sha(data),serve.ASSETS[url[1]][3])
                for path in ('/../AGENTS.md','/not-allowed','/vendor/unknown'):
                    with self.assertRaises(urllib.error.HTTPError):urllib.request.urlopen(base+path)
                req=urllib.request.Request(base+'/record',data=b'{}',headers={'Content-Type':'application/json','Origin':'https://example.invalid'},method='POST')
                with self.assertRaises(urllib.error.HTTPError) as ctx:urllib.request.urlopen(req)
                self.assertEqual(ctx.exception.code,400)
            finally:s.shutdown();t.join()
if __name__=='__main__':unittest.main(argv=[sys.argv[0]],verbosity=2)
