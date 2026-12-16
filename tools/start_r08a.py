"""Run from pinned git show. Leaves the updater and current checkout intact."""
import hashlib,json,os,pathlib,subprocess,sys,shutil,re,tempfile
from pathlib import Path
def need(test,msg):
    if not test:raise SystemExit(msg)
def git(*args):
    return subprocess.check_output(['git','--no-replace-objects',*args],timeout=30)
def stage(ref,folder):
    def show(path):return git('show',ref+':'+path)
    m=json.loads(show('config/browser_candidate_r08a.json'))
    need(m['revision']=='R08A' and m['path']=='labs/babylon_geo_r08a' and set(m['files'])=={'style.css','app.js','index.html','serve.py'},'R08A manifest')
    folder.mkdir(exist_ok=True,parents=True);out=folder/ref
    if not out.exists():
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            path=Path(temp)/'candidate';path.mkdir()
            for name,digest in m['files'].items():
                data=show(m['path']+'/'+name)
                need(hashlib.sha256(data).hexdigest()==digest,'Hash '+name)
                (path/name).write_bytes(data)
            need(not out.exists(),'Gelijktijdige installatie');path.rename(out)
    need(not out.is_symlink() and {p.name for p in out.iterdir()}==set(m['files']),'Controleer R08A map')
    for name,digest in m['files'].items():
        p=out/name
        need(not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==digest,'Bestaand bestand wijkt af '+name)
    return out/'serve.py'
if __name__=='__main__':
    print('CC6 R08A · vastgepinde kandidaat controleren',flush=True)
    tag=sys.argv[1]
    need(re.fullmatch('[a-f0-9]{12,40}',tag),'Ongeldige ref')
    need(git('remote','get-url','origin').decode().strip() in {'https://github.com/cmon87/CC6.git','https://github.com/cmon87/CC6','git@github.com:cmon87/CC6.git','ssh://git@github.com/cmon87/CC6.git'},'Controleer CC6 origin')
    ref=git('rev-parse','--verify',tag+'^{commit}').decode().strip()
    need(ref.startswith(tag),'SHA mismatch')
    git('merge-base','--is-ancestor',ref,'FETCH_HEAD')
    need(shutil.disk_usage(Path.home()).free>=30200000000,'30 GB reserve + 200 MB staging')
    script=stage(ref,Path.home()/'CC6_R08A'/'releases')
    os.execv(sys.executable,[sys.executable,'-I','-B',str(script)])
