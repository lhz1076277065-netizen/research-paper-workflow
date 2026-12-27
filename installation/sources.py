"""Populate the pinned cache. Never execute repository downloads here."""
import argparse, concurrent.futures, hashlib, json, os, shutil, subprocess, tempfile, time
from pathlib import Path
from urllib.request import urlopen,Request
from urllib.parse import quote

def blob(data):
    return hashlib.sha1(b'blob %d\0'%len(data)+data).hexdigest()

def fetch(job):
    dest, repo, commit, name, expected = job
    if dest.exists():
        if dest.is_symlink() or blob(dest.read_bytes())!=expected:raise ValueError(f'Changed cache: {dest}')
        return 0
    api=f'repos/{repo}/git/blobs/{expected}'
    raw=f'https://raw.githubusercontent.com/{repo}/{commit}/'+quote(name,safe='/')
    errors=[]
    for i in range(4):
        try:
            if i in (1,3) and shutil.which('gh'):
                data=subprocess.run(['gh','api','--hostname','github.com','-H','Accept: application/vnd.github.raw+json',api],timeout=50,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE).stdout
            else:
                url=raw if i%2==0 else 'https://api.github.com/'+api
                with urlopen(Request(url,headers={'Accept':'application/vnd.github.raw+json','User-Agent':'academic-research-skills/4.6.2'}),timeout=22) as r:data=r.read(4194305)
            if len(data)>4194304 or blob(data)!=expected:raise ValueError('unexpected blob')
            break
        except Exception as e:
            errors.append(type(e).__name__)
            time.sleep(i+0.2)
    else:raise RuntimeError(f'{repo}/{name}: {errors}')
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent) as f:
        f.write(data);f.flush()
        try:os.link(f.name,dest)
        except FileExistsError:
            if dest.is_symlink() or blob(dest.read_bytes())!=expected:raise
    return 1

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--cache',type=Path,default=Path.home()/'.codex/academic-research-source-cache')
    a=p.parse_args()
    root=a.cache.resolve()
    folder=Path(__file__).resolve().parents[1]/'academic-research-skills/skills/research-paper-workflow/assets'
    idx=json.loads((folder/'capability-index.json').read_text())
    caps={c['id']:c for c in idx['capabilities']+idx['additional_entries']}
    for item in json.loads((folder/'native-pins.json').read_text()).values():caps[item['id']]['required_files'].append(item)
    jobs={}
    for uid,c in caps.items():
        for x in c['required_files']:
            dest=root/uid/c['commit']/x['path']
            if not dest.resolve().is_relative_to(root):raise ValueError('invalid destination')
            job=(dest,c['repository'],c['commit'],x['path'],x['blob'])
            if job!=jobs.setdefault(dest,job):raise ValueError('conflicting pins')
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        done=0;errors=[]
        for f in concurrent.futures.as_completed([pool.submit(fetch,j) for j in jobs.values()]):
            try:done+=f.result()
            except Exception as e:errors.append(str(e));print(e,flush=True)
    print('repositories',len({c['repository'] for c in caps.values()}),'files',len(jobs),'new',done,'errors',len(errors))
    if errors:raise SystemExit(1)
if __name__=='__main__':main()
