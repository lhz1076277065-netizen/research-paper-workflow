"""Reproduce reviewed local software under the existing phase budget. No shell or auto-install."""
from pathlib import Path
import json
import os
import re
import sys
import uuid
import subprocess

import capabilities as C
import professional_flow as F
import phase_control as P
from discovery import require, check_text


def metadata(links, enabled):
    results=[]
    for link in links:
        row=dict(link=link,status='offline')
        results.append(row)
        if not enabled:
            continue
        gh=re.fullmatch(r'https?://github\.com/([\w.-]+/[\w.-]+)',link)
        doi=re.fullmatch(r'https?://doi\.org/(10\.5281/zenodo\.\d+)',link)
        if not (gh or doi):
            continue
        url=('https://api.github.com/repos/'+gh[1].removesuffix('.git') if gh else
             'https://api.datacite.org/dois/'+doi[1])
        try:
            raw=subprocess.check_output(['curl','-q','--fail','--silent','--max-time','6',
                                         '--max-filesize','2097152',url],timeout=8)
            obj=json.loads(raw)
            if gh:
                row.update(status='metadata_only',name=obj['full_name'],branch=obj['default_branch'])
            else:
                info=obj['data']['attributes']
                row.update(status='metadata_only',name=info['titles'][0]['title'],version=info.get('version'))
        except (OSError,subprocess.SubprocessError,KeyError,IndexError,ValueError,TypeError):
            row['status']='unverified'
    return results


def run(path,start,args):
    v=start['v4']
    spec=v.get('discovery',{})
    require(spec.get('software') and spec.get('repo'),'需要可审查的本地软件包，begin --repository 指定')
    repo=Path(spec['repo'])
    folder=Path(v['dir'])
    require(not (folder/'software.json').exists(),'已有复现结果，保留或 reset 后重做')
    require(args.entry and args.verify and args.arguments,'需要经审查的仓库入口、参数 JSON 数组和独立复核程序')
    entry=C.path_under(repo,args.entry)
    require(entry.suffix=='.py' and entry.is_file(),'仅支持经审查的 Python 源文件入口')
    command_args=json.loads(args.arguments)
    require(isinstance(command_args,list) and all(isinstance(x,str) for x in command_args)
            and any('{out}' in x for x in command_args),'命令参数需含 {out} 输出目录')
    entry_ref=F.ref(entry)
    verifier=F.ref(args.verify)
    require(verifier['sha256']!=entry_ref['sha256'],'必须独立复算')
    attempt=folder/uuid.uuid4().hex
    out=attempt/'outputs'
    out.mkdir(parents=True)
    cmd=[sys.executable,'-B',str(Path(__file__).resolve()),str(repo),str(entry),str(out),
         *[s.replace('{out}',str(out)) for s in command_args]]
    before=manifest(repo)
    F.save_new(attempt/'command.json',cmd)
    for ref in spec['extra']+spec['threshold_sources']:
        F.verify(ref)
    result=P.run(path,cmd,attempt/'run.log',start['capability'],start['id'],professional_start=start)
    F.save_new(attempt/'exit.json',result)
    require(result['returncode']==0 and not result['stop_reasons'],'原软件执行失败，保留日志 '+str(attempt))
    outputs=[F.ref(p) for p in sorted(out.rglob('*')) if p.is_file() and not p.is_symlink()
             and p.resolve().is_relative_to(out) and p.stat().st_size]
    require(outputs,'没有原软件输出')
    log=attempt/'verify.json'
    check_cmd=[sys.executable,'-B',verifier['path'],str(repo),str(out)]
    check=P.run(path,check_cmd,log,start['capability'],start['id'],professional_start=start)
    require(check['returncode']==0 and not check['stop_reasons'],'复算失败 '+str(attempt))
    proof=C.load(log)
    require(proof.get('passed') is True and proof.get('outputs')=={str(Path(r['path']).relative_to(out)):r['sha256'] for r in outputs},
            '独立复核未绑定全部实际输出')
    check_text(proof.get('comparison'),'复算比较')
    check_text(proof.get('negative_control'),'故障或边界样例')
    require(manifest(repo)==before,'执行过程中仓库源文件发生变化')
    for r in outputs+[entry_ref,verifier]:
        F.verify(r)
    F.validate_start(C.load(C.index_path()),start)
    files=[F.ref(attempt/k) for k in ('command.json','exit.json','verify.json')]
    if (attempt/'run.log').stat().st_size:
        files.append(F.ref(attempt/'run.log'))
    record=dict(step=start['id'],entry=entry_ref,verifier=verifier,outputs=outputs,repository=before,
                files=files,command=cmd,check=check_cmd,comparison=proof['comparison'],
                negative_control=proof['negative_control'],status='local_replay')
    F.save_new(folder/'software.json',record)
    return dict(receipt=str(folder/'software.json'),comparison=proof['comparison'],outputs=len(outputs),next='finish')


def manifest(repo):
    paths=[]
    for d in ('src','data','tests','R','examples'):
        base=repo/d
        if base.is_dir() and not base.is_symlink():
            paths.extend(p for p in base.rglob('*') if p.suffix.lower() in
                         {'.py','.r','.csv','.tsv','.json','.yaml','.yml','.toml','.jl','.js','.cpp','.rs'})
    paths.extend(p for p in repo.iterdir() if p.suffix.lower() in {'.py','.toml','.yml','.txt','.json','.md'})
    return [F.ref(p) for p in sorted(set(paths)) if p.is_file() and not p.is_symlink()
            and p.resolve().is_relative_to(repo) and p.stat().st_size]


def verify(start,answer,verdict):
    require(isinstance(answer,dict),'缺软件核查记录')
    for key in ('availability','archive','reproduction','figure_check','failure_case'):
        check_text(answer.get(key),key)
    v=start['v4']
    receipt=Path(v['dir'])/'software.json'
    if not receipt.is_file():
        require(verdict=='revise','未证明软件运行，不能声称软件可复现。审稿可明确退修')
        return dict(status='not_verified')
    data=C.load(receipt)
    require(data['step']==start['id'] and data['outputs'] and data['status']=='local_replay','复现记录不符')
    require(manifest(Path(v['discovery']['repo']))==data['repository'],'软件源码或输入版本已变化')
    for ref in data['outputs']+data['files']+[data['entry'],data['verifier']]:
        F.verify(ref)
    return dict(status='local_replay',receipt=F.ref(receipt),outputs=data['outputs'])


if __name__=='__main__':
    # Executed only by the explicit reproduce action. The host sandbox still applies.
    import runpy
    repo,entry,out=map(Path,sys.argv[1:4])
    sys.argv=[str(entry),*sys.argv[4:]]
    os.chdir(out)
    os.environ.update(MPLBACKEND='Agg',MPLCONFIGDIR=str(out.parent/'mpl'))
    sys.path[:0]=[str(repo/'src'),str(repo),str(entry.parent)]
    for parent in [repo/'src',repo]:
        if entry.is_relative_to(parent) and (entry.parent/'__init__.py').exists():
            runpy.run_module('.'.join(entry.relative_to(parent).with_suffix('').parts),run_name='__main__')
            break
    else:
        runpy.run_path(str(entry),run_name='__main__')
