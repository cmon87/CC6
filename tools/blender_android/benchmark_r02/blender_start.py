import hashlib,json,pathlib,runpy,zipfile
script=pathlib.Path(SCRIPT);archive=pathlib.Path(ARCHIVE);folder=script.parent
data=runpy.run_path(str(script),run_name='__main__',init_globals={'TELEMETRY':TELEMETRY,'SESSION':SESSION})
out=pathlib.Path(data['OUT']);report=out/'report.json';r=json.loads(report.read_text())
proof=out.parent/(out.name+'_BEWIJS.zip')
def write():
    tmp=report.with_suffix('.tmp');tmp.write_text(json.dumps(r,indent=2));tmp.replace(report)
def bundle():
    tmp=proof.with_suffix('.tmp')
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_STORED) as z:
        z.write(report,'report.json')
        if (out/'progress.json').is_file(): z.write(out/'progress.json','progress.json')
        for f in sorted(out.glob('*.png')): z.write(f,f.name)
    with zipfile.ZipFile(tmp) as z:
        if z.testzip() is not None: raise RuntimeError('Evidence ZIP corrupt')
    tmp.replace(proof)
r['transport_cleanup']='NOT_RUN';write();bundle()
if r.get('completed') and r.get('status')=='PASS' and r.get('cleanup')=='PASS' and len(r.get('levels',[]))==6 and r.get('script_sha256')==hashlib.sha256(script.read_bytes()).hexdigest():
    try:
        if hashlib.sha256(archive.read_bytes()).hexdigest()!=ARCHIVE_SHA256: raise RuntimeError('ZIP changed')
        archive.unlink();r['transport_cleanup']='PASS: installation ZIP removed'
    except Exception as e: r['transport_cleanup']='INCONCLUSIVE: '+str(e)
else: r['transport_cleanup']='NOT_RUN: incomplete/limited benchmark; installation kept'
write();bundle()
# Stop the Termux battery monitor even when a test was stopped.
(folder/'done').write_text('complete')
# On success, remove only our temporary files. The monitor may still be asleep.
if r['transport_cleanup'].startswith('PASS'):
    try:
        for f in [script,folder/'blender_start.py',folder/'telemetry.json',folder/'session.json',folder/'done']:
            f.unlink(missing_ok=True)
        folder.rmdir()
    except OSError: pass
print('CC6 benchmark evidence:',proof,flush=True)
try:
    import bpy
    def notice(self, context):
        self.layout.label(text='Benchmark R01: '+r['status'])
        self.layout.label(text='Bewijs in Download: '+proof.name)
    bpy.context.window_manager.popup_menu(notice,title='CC6 Benchmark R02',icon='INFO')
except Exception: pass
