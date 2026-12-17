import hashlib, json, pathlib, runpy, zipfile
from datetime import datetime, timezone
script=pathlib.Path(SCRIPT); archive=pathlib.Path(ARCHIVE)
data=runpy.run_path(str(script),run_name='__main__')
out=pathlib.Path(data['OUT']); report=out/'report.json'
r=json.loads(report.read_text())
r['battery_before']=BATTERY
r['battery_after']={'status':'NOT_RUN','utc':datetime.now(timezone.utc).isoformat()}
try:
    temp=int(pathlib.Path('/sys/class/power_supply/battery/temp').read_text().strip())
    r['battery_after']={'status':'PASS','source':'battery sysfs (tenths of degree Celsius; not GPU temperature)','temperature_c':temp/10,'utc':datetime.now(timezone.utc).isoformat()}
except (OSError,ValueError):
    pass
proof=out.parent/(out.name+'_BEWIJS.zip')
def write():
    tmp=report.with_suffix('.tmp');tmp.write_text(json.dumps(r,indent=2));tmp.replace(report)
def bundle():
    tmp=proof.with_suffix('.tmp')
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
        z.write(report,'report.json')
        for f in sorted(out.glob('frame_*.png')): z.write(f,f.name)
    with zipfile.ZipFile(tmp) as z:
        if z.testzip() is not None: raise RuntimeError('Evidence ZIP corrupt')
    tmp.replace(proof)
r['transport_cleanup']='NOT_RUN'
write()
bundle()
if (r.get('completed') and r.get('status')=='PASS' and r.get('cleanup')=='PASS'
        and len(r.get('frames',[]))==3 and r.get('script_sha256')==hashlib.sha256(script.read_bytes()).hexdigest()):
    try:
        if hashlib.sha256(archive.read_bytes()).hexdigest()!=ARCHIVE_SHA256: raise RuntimeError('ZIP changed')
        archive.unlink()
        r['transport_cleanup']='PASS: original installation ZIP removed'
        try:
            script.unlink();(script.parent/'blender_start.py').unlink();script.parent.rmdir()
            r['temporary_script_cleanup']='PASS'
        except OSError as e: r['temporary_script_cleanup']='INCONCLUSIVE: '+str(e)
    except Exception as e: r['transport_cleanup']='INCONCLUSIVE: '+str(e)
else: r['transport_cleanup']='NOT_RUN: incomplete/failed test; installation kept'
write();bundle()
print('CC6: evidence ZIP',proof,flush=True)
try:
    import bpy
    def notice(self, context):
        self.layout.label(text='Render R01: '+r['status'])
        self.layout.label(text='Bewijs in Download: '+proof.name)
    bpy.context.window_manager.popup_menu(notice,title='CC6 Render R01',icon='INFO')
except Exception: pass
