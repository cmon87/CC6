import hashlib,json,os,pathlib,shutil,subprocess,tempfile,zipfile,unittest,types
from unittest.mock import patch
from install_preview_r07e import r07e_prepare_assets
# Simulate the embedded server globals without invoking the existing renderer.
g=r07e_prepare_assets.__globals__;g.update({k:globals()[k] for k in ('hashlib','os','pathlib','shutil','subprocess','zipfile')});g['need']=lambda ok,msg:None if ok else (_ for _ in ()).throw(ValueError(msg));g['sha']=lambda p:hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
class Install(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.tmp.name);self.source=self.root/'source.zip';self.files={'radion_land_r07e.glb':b'glTF-land-test','radion_buildings_r07e.glb':b'glTF-buildings-test'};self.expected={k:{'bytes':len(v),'sha256':hashlib.sha256(v).hexdigest()} for k,v in self.files.items()};self.makezip(self.files);self.calls=0
 def tearDown(self):self.tmp.cleanup()
 def makezip(self,files):
  with zipfile.ZipFile(self.source,'w') as z:
   for k,v in files.items():z.writestr(k,v)
  self.archive_sha=g['sha'](self.source)
 def dl(self,remote,dest):self.calls+=1;shutil.copyfile(self.source,dest)
 def install(self,archive_sha=None,expected=None):
  with patch('shutil.disk_usage',return_value=types.SimpleNamespace(free=40_000_000_000)):
   return r07e_prepare_assets(self.root/'cache','drive:test',archive_sha or self.archive_sha,expected or self.expected,self.dl)
 def test_install_resume(self):
  p=self.install();self.assertEqual(self.calls,1);self.assertEqual(self.install(),p);self.assertEqual(self.calls,1);self.assertFalse((p.parent/('.stage-'+self.archive_sha[:16])).exists())
 def test_bad_archive_preserves_partial(self):
  bad='0'*64
  with self.assertRaisesRegex(ValueError,'hash/size mismatch'):self.install(bad)
  self.assertTrue((self.root/'cache'/('.stage-'+bad[:16])/'source.zip').exists())
  with self.assertRaisesRegex(ValueError,'partial archive conflict'):self.install(bad)
  self.assertEqual(self.calls,1)
 def test_wrong_member(self):
  d=dict(self.files);d['radion_land_r07e.glb']=b'wrong';self.makezip(d)
  with self.assertRaisesRegex(ValueError,'member size mismatch'):self.install()
 def test_corrupt_installed(self):
  p=self.install();(p/'radion_land_r07e.glb').write_bytes(b'changed')
  with self.assertRaisesRegex(ValueError,'asset identity conflict'):self.install()
  self.assertEqual(self.calls,1)
 def test_insufficient_storage(self):
  with patch('shutil.disk_usage',return_value=types.SimpleNamespace(free=29_000_000_000)):
   with self.assertRaisesRegex(ValueError,'storage reserve'):r07e_prepare_assets(self.root/'cache','drive:test',self.archive_sha,self.expected,self.dl)
  self.assertEqual(self.calls,0)
 def test_staged_verified_archive_resume(self):
  stage=self.root/'cache'/('.stage-'+self.archive_sha[:16]);stage.mkdir(parents=True);shutil.copyfile(self.source,stage/'source.zip');p=self.install();self.assertEqual(self.calls,0);self.assertTrue(p.is_dir())
 def test_real_command_path(self):
  def run(args,**kw):
   self.assertEqual(args[:3],['rclone','copyto','drive:test'])
   self.assertNotIn('--max-size',args)
   self.assertEqual(args[args.index('--max-transfer')+1],'16Mi')
   self.assertEqual(args[args.index('--cutoff-mode')+1],'HARD')
   self.assertTrue(kw['check']);self.assertEqual(kw['timeout'],75)
   shutil.copyfile(self.source,args[3]);self.calls+=1
  with patch('shutil.disk_usage',return_value=types.SimpleNamespace(free=40_000_000_000)),patch('subprocess.run',side_effect=run):
   p=r07e_prepare_assets(self.root/'cache','drive:test',self.archive_sha,self.expected)
   self.assertTrue(p.is_dir());self.assertEqual(self.calls,1)
if __name__=='__main__':unittest.main(verbosity=2)
