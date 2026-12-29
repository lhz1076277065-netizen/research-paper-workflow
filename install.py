"""Install the complete, verified V4.8.0 suite. No network or elevated privileges."""
import argparse, hashlib, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
if sys.version_info < (3,11) or os.name != 'posix':
    sys.exit('Use Python 3.11+ on macOS, Linux or WSL.')
import fcntl
BASE=Path(__file__).resolve().parent
SRC=BASE/'academic-research-skills/skills'
VERSION='4.8.0'
def manifest(path):
    out={}
    for f in sorted(path.rglob('*')):
        if f.is_symlink():raise ValueError(f'Symlink: {f}')
        if f.is_dir() or f.name=='.DS_Store' or f.suffix=='.pyc' and '__pycache__' in f.parts:continue
        if not f.is_file():raise ValueError(f'Unexpected file: {f}')
        out[f.relative_to(path).as_posix()]=hashlib.sha256(f.read_bytes()).hexdigest()
    return out

def install(args):
    data=json.loads((BASE/'installation/manifest.json').read_text())
    names=sorted(data)
    if len(names)!=19 or 'research-paper-workflow' not in names:raise ValueError('Incomplete suite')
    for n in names:
        if not n.replace('-','').isalnum() or (SRC/n).is_symlink() or manifest(SRC/n)!=data[n]:raise ValueError('Source mismatch: '+n)
        s=(SRC/n/'SKILL.md').read_text()
        if f'name: {n}\n' not in s or f'version: "{VERSION}"' not in s:raise ValueError(n)
    root=args.dest.expanduser().resolve()
    if root.is_relative_to(SRC) or SRC.is_relative_to(root):raise ValueError('Target overlaps source')
    root.mkdir(exist_ok=True,parents=True)
    with (root.parent/'.research-skills.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        changed=[]
        for n in names:
            dst=root/n
            if dst.is_symlink() or dst.exists() and not dst.is_dir():raise ValueError(str(dst))
            if not dst.exists() or manifest(dst)!=data[n]:changed.append(n)
        if changed and args.check:raise ValueError('Missing or changed: '+', '.join(changed))
        if not args.replace and any((root/n).exists() for n in changed):raise ValueError('Existing changes. Use --replace to keep a backup outside skills.')
        if changed:
            temp=Path(tempfile.mkdtemp(prefix='rpw-stage-',dir=root.parent))
            old=temp/'previous';old.mkdir()
            moved=[]
            try:
                for n in changed:
                    shutil.copytree(SRC/n,temp/n,ignore=shutil.ignore_patterns('__pycache__','*.pyc','.DS_Store'))
                    if manifest(temp/n)!=data[n]:raise ValueError(n)
                for n in changed:
                    dst=root/n
                    if dst.exists():dst.rename(old/n)
                    moved.append(n)
                    (temp/n).rename(dst)
                for n in names:
                    if manifest(root/n)!=data[n]:raise ValueError(n)
            except BaseException:
                for n in reversed(moved):
                    if (root/n).exists():(root/n).rename(temp/n)
                    if (old/n).exists():(old/n).rename(root/n)
                raise
            finally:
                if any(old.iterdir()):print('Preserved previous files:',old)
                else:shutil.rmtree(temp)
        print(VERSION,'verified',len(names),'updated',len(changed),root)
    with tempfile.TemporaryDirectory() as d:
        wf=root/'research-paper-workflow/scripts/workflow.py'
        subprocess.run([sys.executable,'-B',str(wf),'routes'],cwd=d,check=True,stdout=subprocess.DEVNULL)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dest',type=Path,default=Path.home()/'.agents/skills')
    g=p.add_mutually_exclusive_group()
    g.add_argument('--replace',action='store_true');g.add_argument('--check',action='store_true')
    install(p.parse_args())
