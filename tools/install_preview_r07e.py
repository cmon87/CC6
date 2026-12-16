# R07E preview asset installer. Embedded verbatim in allowlisted serve.py.
def r07e_prepare_assets(root, remote, archive_sha, expected, download=None):
    """Install the exact released GLBs; immutable local cache, private lock, no runtime downloads."""
    import fcntl
    root=pathlib.Path(root);root.mkdir(mode=0o700,parents=True,exist_ok=True)
    need(not root.is_symlink(),'R07E asset root must be a normal directory')
    target=root/archive_sha[:16];stage=root/('.stage-'+archive_sha[:16]);archive=stage/'source.zip'
    def verify(path):
        need(path.is_dir() and not path.is_symlink(),'R07E asset directory missing or invalid')
        for name,rec in expected.items():
            p=path/name;need(p.is_file() and not p.is_symlink() and p.stat().st_size==rec['bytes'] and sha(p)==rec['sha256'],'R07E asset identity conflict: '+name)
    with (root/'install.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if target.exists():verify(target);return target
        need(shutil.disk_usage(root).free>=30_200_000_000,'R07E storage reserve plus staging')
        stage.mkdir(mode=0o700,exist_ok=True);need(not stage.is_symlink(),'R07E staging path invalid')
        if archive.exists():need(archive.is_file() and not archive.is_symlink() and sha(archive)==archive_sha,'R07E partial archive conflict; preserve '+str(archive))
        else:
            print('R07E: geverifieerd RADION pakket herstellen vanaf Drive',flush=True)
            if download is None:
                subprocess.run(['rclone','copyto',remote,str(archive),'--immutable','--max-transfer','16Mi','--cutoff-mode','HARD','--contimeout','15s','--timeout','45s','--retries','1','--low-level-retries','2'],check=True,timeout=75)
            else:download(remote,archive)
            need(archive.is_file() and not archive.is_symlink() and archive.stat().st_size<=16*1024*1024 and sha(archive)==archive_sha,'R07E archive hash/size mismatch; staging retained')
        work=stage/'assets';work.mkdir(mode=0o700,exist_ok=True);need(not work.is_symlink(),'R07E staging assets invalid')
        with zipfile.ZipFile(archive) as z:
            entries=z.infolist();need(len(entries)<=16 and sum(x.file_size for x in entries)<=24*1024*1024,'R07E ZIP bounds');need(len({x.filename for x in entries})==len(entries),'R07E duplicate ZIP member');need(z.testzip() is None,'R07E ZIP CRC mismatch')
            for name,rec in expected.items():
                info=z.getinfo(name);need(info.file_size==rec['bytes'],'R07E ZIP member size mismatch: '+name);raw=z.read(info);need(hashlib.sha256(raw).hexdigest()==rec['sha256'],'R07E ZIP member hash mismatch: '+name);p=work/name
                if p.exists():need(p.is_file() and not p.is_symlink() and sha(p)==rec['sha256'],'R07E staging conflict: '+name)
                else:
                    with p.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
        verify(work);need(not target.exists(),'R07E target conflict');os.rename(work,target);verify(target)
        # Only our verified transport copy is removed; Drive source and installed assets remain.
        archive.unlink();stage.rmdir()
        print('R07E: RADION assets lokaal geverifieerd',flush=True);return target
