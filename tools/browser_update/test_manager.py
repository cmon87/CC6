"""Local Git + subprocess/HTTP fixture. No native GPU or live Drive claim."""
import hashlib,http.server,json,pathlib,subprocess,tempfile,threading,time,unittest,urllib.request,urllib.error
from unittest.mock import patch
import manager as m

SERVER='''import hashlib,http.server,json,pathlib
ROOT=pathlib.Path(__file__).parent
REVISION='REV'
def preflight():\n    BEHAVIOR
class Handler(http.server.BaseHTTPRequestHandler):
 def do_GET(self):
  if self.path=='/':
   raw=(ROOT/'index.html').read_bytes();self.send_response(200);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw);return
  if self.path!='/health':self.send_error(404);return
  raw=json.dumps({'revision':REVISION,'port':self.server.server_port,'code_sha256':{n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in ('app.js','index.html','style.css','serve.py')}}).encode();self.send_response(200);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
'''
class FixtureManager(m.Manager):
 def validate_repo(self):pass # fixture uses local temp repo, production validates exact origin
 def git(self,*args,timeout=30):
  p=subprocess.run(['git','-C',str(self.repo),*args],capture_output=True,timeout=timeout);m.need(p.returncode==0,'Fixture Git failure: '+args[0]);return p.stdout
class Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.tmp.name);self.repo=self.root/'repo';self.repo.mkdir()
  self.git('init','-q','-b','candidate/migration-r00');self.git('config','user.email','fixture@example.invalid');self.git('config','user.name','Fixture');self.git('remote','add','origin',str(self.repo));self.git('commit','--allow-empty','-qm','base');self.base=self.git('rev-parse','HEAD').strip()
  self.manager=FixtureManager(self.repo,self.root/'manager',base=self.base);self.disk=patch.object(m.shutil,'disk_usage',return_value=type('Disk',(),{'free':40_000_000_000})());self.disk.start()
 def tearDown(self):self.manager.close();self.disk.stop();self.tmp.cleanup()
 def git(self,*a):return subprocess.check_output(['git','-C',str(self.repo),*a],stderr=subprocess.DEVNULL,text=True)
 def release(self,rev='R03C',bad=False,wrong_hash=False):
  path='labs/babylon_geo_'+rev.lower();d=self.repo/path;d.mkdir(parents=True,exist_ok=True)
  for n in m.FILES:(d/n).write_text(SERVER.replace('REV',rev).replace('BEHAVIOR','raise RuntimeError("fixture failure")' if bad else 'pass') if n=='serve.py' else rev+' '+n)
  files={n:m.sha((d/n).read_bytes()) for n in m.FILES}
  if wrong_hash:files['app.js']='0'*64
  p=self.repo/m.MANIFEST;p.parent.mkdir(exist_ok=True);p.write_text(json.dumps({'schema':1,'revision':rev,'path':path,'files':files}));self.git('add','.');self.git('commit','-qm',rev);return self.git('rev-parse','HEAD').strip()
 def test_install_update_rollback_and_docs_only(self):
  a=self.release();self.assertEqual(self.manager.inspect()['ref'],a);self.manager.activate(a);p=self.manager.child;self.assertTrue(self.manager.snapshot()['running']);self.assertEqual(self.manager.state['current'],a)
  self.git('commit','--allow-empty','-qm','docs only');self.assertIsNone(self.manager.inspect())
  b=self.release('R03D');self.assertEqual(self.manager.inspect()['ref'],b);self.manager.activate(b);self.assertIsNotNone(p.poll());self.assertEqual(self.manager.state,{'current':b,'previous':a});self.manager.activate(a,rollback=True);self.assertEqual(self.manager.state,{'current':a,'previous':b});self.assertTrue(self.manager.snapshot()['running']);self.assertEqual(json.loads(self.manager.state_path.read_text())['current'],a)
 def test_failed_launch_preserves_active(self):
  a=self.release();self.manager.activate(a);old=self.manager.child;port=self.manager.child_port;b=self.release('R03D',bad=True)
  with self.assertRaises(ValueError):self.manager.activate(b)
  self.assertEqual(self.manager.state['current'],a);self.assertIs(self.manager.child,old);self.assertIsNone(old.poll());self.assertEqual(self.manager.child_port,port)
 def test_hash_rejection_and_no_overwrite(self):
  a=self.release();self.manager.activate(a);d=self.manager.releases/a;(d/'app.js').write_text('changed')
  with self.assertRaises(ValueError):self.manager.stage(a,self.manager.spec(a))
  self.assertEqual((d/'app.js').read_text(),'changed');b=self.release('R03D',wrong_hash=True)
  with self.assertRaises(ValueError):self.manager.activate(b)
  self.assertFalse((self.manager.releases/b).exists());self.assertEqual(self.manager.state['current'],a);self.assertEqual(list(self.manager.releases.glob('.stage-*')),[])
 def test_reject_wrong_origin_and_path(self):
  with self.assertRaises(ValueError):m.Manager(self.repo,self.root/'other',base=self.base).validate_repo()
  self.release();p=self.repo/m.MANIFEST;d=json.loads(p.read_text());d['path']='../../escape';p.write_text(json.dumps(d));self.git('add','.');self.git('commit','-qm','bad path');ref=self.git('rev-parse','HEAD').strip()
  with self.assertRaises(ValueError):self.manager.spec(ref)
 def test_http_token_origin_and_busy(self):
  self.release();s=http.server.ThreadingHTTPServer(('127.0.0.1',0),m.Handler);s.manager=self.manager;s.token='testtoken';t=threading.Thread(target=s.serve_forever,daemon=True);t.start();url=f'http://127.0.0.1:{s.server_port}'
  def post(path='/check',origin=url,token='testtoken',data=b'{}'):
   req=urllib.request.Request(url+path,data=data,headers={'Origin':origin,'X-CC6-Token':token,'Content-Type':'application/json'});return urllib.request.urlopen(req,timeout=5)
  try:
   with urllib.request.urlopen(url+'/status') as r:self.assertEqual(json.load(r)['job']['state'],'idle')
   for kwargs in [{'origin':'http://evil.invalid'},{'token':'bad'},{'data':b'{"cmd":"x"}'},{'path':'/shell'}]:
    with self.assertRaises(urllib.error.HTTPError):post(**kwargs)
   with patch.object(self.manager,'inspect',side_effect=lambda:time.sleep(.5)):
    with post() as r:self.assertEqual(r.status,202)
    with self.assertRaises(urllib.error.HTTPError):post()
    time.sleep(.65);self.assertEqual(self.manager.snapshot()['job']['state'],'success')
   with urllib.request.urlopen(url+'/') as r:self.assertIn(b'testtoken',r.read());self.assertIn("frame-ancestors 'none'",r.headers['Content-Security-Policy'])
  finally:s.shutdown();s.server_close();t.join()
if __name__=='__main__':unittest.main(verbosity=2)
