"""Termux launcher for the isolated CC6 Blender render R01 diagnostic."""
import hashlib
import json
from datetime import datetime, timezone
import pathlib
import subprocess
import sys
import tempfile
import zipfile

archive = pathlib.Path(sys.argv[0]).resolve(strict=True)
download = pathlib.Path('/storage/emulated/0/Download').resolve(strict=True)
if archive.parent != download or archive.suffix.lower() != '.zip':
    sys.exit('Plaats het ZIP bestand rechtstreeks in Download.')
archive_digest = hashlib.sha256(archive.read_bytes()).hexdigest()
with zipfile.ZipFile(archive) as z:
    if z.testzip() is not None:
        sys.exit('ZIP beschadigd; bestand behouden.')
    source = z.read('CC6_Blender_Render_R01.py')
    wrapper = z.read('blender_start.py').decode('utf-8')
    expected = z.read('script.sha256').decode('ascii').strip()
if hashlib.sha256(source).hexdigest() != expected:
    sys.exit('Scriptintegriteit onjuist; ZIP behouden.')
folder = pathlib.Path(tempfile.mkdtemp(prefix='CC6_Render_R01_start_', dir=download))
script = folder / 'CC6_Blender_Render_R01.py'
entry = folder / 'blender_start.py'
battery={'status':'NOT_RUN','utc':datetime.now(timezone.utc).isoformat()}
try:
    b=subprocess.run(['termux-battery-status'],capture_output=True,text=True,timeout=5)
    if b.returncode==0:
        battery={'status':'PASS','utc':datetime.now(timezone.utc).isoformat(),'data':json.loads(b.stdout)}
except (OSError,ValueError,subprocess.TimeoutExpired):
    pass
script.write_bytes(source)
entry.write_text('ARCHIVE = ' + repr(str(archive)) + '\nARCHIVE_SHA256 = ' + repr(archive_digest)
                 + '\nSCRIPT = ' + repr(str(script)) + '\nBATTERY = ' + repr(battery) + '\n' + wrapper, encoding='utf-8')
print('CC6 render R01: Blender wordt gestart. Rapport in Download. ZIP blijft bij fout.', flush=True)
try:
    result = subprocess.run(['am','start','-W','-n','org.blender.blender/.BlenderActivity','--es','args',
                             '--python ' + str(entry)], timeout=45, capture_output=True, text=True)
    print(result.stdout, result.stderr, sep='\n', flush=True)
    if result.returncode or 'Error:' in result.stderr or 'Error:' in result.stdout:
        sys.exit('Blender niet gestart; ZIP en diagnostiek blijven behouden.')
except subprocess.TimeoutExpired:
    sys.exit('Start niet bevestigd; ZIP en diagnostiek blijven behouden.')
