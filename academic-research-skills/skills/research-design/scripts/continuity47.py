"""Project-scoped, local-only continuity. Evidence may be reused, authority may not."""
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import sys

import independent as I
import phase_control as P
from independent import require


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,
                                     allow_nan=False).encode()).hexdigest()


def identity(root):
    if (root/'autonomy.json').is_file():
        state=P.load(root/'autonomy.json')
        token=[state['created'],state['goal'],state.get('input')]
    else:
        token=P.load(root/'.research-v4/project.json')['id']
    return digest([str(root.resolve()),token])


def local(root,name):
    p=root/name
    require(not Path(name).is_absolute() and '..' not in Path(name).parts and
            p.resolve().is_relative_to(root.resolve()) and not p.is_symlink() and p.is_file(),
            '需项目内可核对的相对路径')
    return p


def confirmations(root,request=None):
    """Keep a locator, never copy personal answers or credentials to the workflow."""
    path=root/'.rpw-author.json'
    key=identity(root)
    require(not path.is_symlink(),'确认记录不能使用链接')
    if request is not None:
        with P.locked(path):
            book=P.load(path) if path.exists() else dict(project=key,entries={})
            require(book['project']==key,'作者记录与项目不符')
            rows=request['answers']
            require(request['project']==key and isinstance(rows,list) and rows,'需本项目的原始回答')
            for row in rows:
                name=row['key']
                require(isinstance(name,str) and name.strip() and row.get('kind') in
                        ('contribution','identity','funding','conflict','rights','ethics','disclosure','other'),
                        '作者事实不能作为新操作授权')
                f=local(root,row['source'])
                require(I.sha(f)==row.get('sha256') and f.stat().st_size<=8*1024**2,'原始回答来源改变')
                quote=row.get('quote')
                require(isinstance(quote,str) and quote.strip() and f.read_text().count(quote)==1,
                        '回答必须能定位到唯一原文，选择题应含题号和回答')
                refs=row.get('depends_on')
                require(isinstance(refs,dict) and refs and all(I.sha(local(root,k))==v for k,v in refs.items()),
                        '需真实绑定相应的事实范围，不能跨项目或版本套用')
                entry=dict(source=row['source'],sha256=row['sha256'],kind=row['kind'],
                           quote_sha256=digest(quote),depends_on=refs)
                entries=book['entries'].setdefault(name,[])
                if entries and entries[-1]==entry:continue
                if entries:
                    require(row.get('supersedes')==digest(entries[-1]),'出现不同回答，先核对原记录')
                entries.append(entry)
            P.save(path,book)
            path.chmod(0o600)
    if not path.is_file():return {}
    book=P.load(path)
    require(book['project']==key,'作者记录与项目不符')
    result={}
    for name,versions in book['entries'].items():
        row=versions[-1]
        try:
            ok=I.sha(local(root,row['source']))==row['sha256'] and all(
                I.sha(local(root,k))==v for k,v in row['depends_on'].items())
        except (ValueError,OSError):
            ok=False
        result[name]=dict(state='on_file' if ok else 'recheck',receipt=digest(row),
                          kind=row['kind'],source=row['source'],authority=False)
    return result


def history(rounds):
    """Inventory observations across versions. No claim that a previous vote carries over."""
    full=sum(not r['targeted'] for r in rounds)
    follow=len(rounds)-full
    incomplete=sum(bool(r['missing'] or not r['sealed'] or r['errors']) for r in rounds)
    return dict(full_used=full,followups_used=follow,full_left=max(0,1-full),
                followups_left=max(0,2-follow),incomplete=incomplete,
                repeated_full=full>1,dispatch=False)


def preview(root):
    """Read active evidence without starting a project, dispatch or network request."""
    root=Path(root).resolve()
    token=identity(root)
    out=dict(project=token,confirmations=confirmations(root),dispatch=False,
             publication_authorized=False,retained=[],recheck=[])
    path=root/'autonomy.json'
    if not path.exists():
        meta=P.load(root/'.research-v4/project.json')
        require((root/meta['phase']).resolve().is_relative_to(root),'专业阶段指针越界')
        import workflow
        phase=P.load(root/meta['phase'])
        out['version']=phase.get('workflow_version')
        require(phase['id']==meta['id'],'项目和阶段不一致')
        out['steps']=workflow.assess(phase)
        for name,state in out['steps'].items():
            if state=='verified' or state.startswith('stale') or state in ('blocked','needs_revision'):
                out['retained' if state=='verified' else 'recheck'].append(name)
        return out
    import panel
    state=P.load(path)
    out.update(version=state['version'],status=state['status'],stage=state['stage'],
               paused=(root/'PAUSE').exists(),unresolved=len(state.get('unresolved',[])))
    def check(name,ok):
        out['retained' if ok else 'recheck'].append(name)
    initial=state.get('input') or state.get('authored_snapshot')
    if not initial and (root/'round1/snapshot.json').is_file():
        initial=P.load(root/'round1/snapshot.json')
    if initial:
        check('snapshot',panel.manifest(root/'snapshot')==initial)
    for i,branch in enumerate(state.get('branches',[])):
        if branch.get('failed'):continue
        folder=Path(branch['study']).resolve()
        ok=(folder.is_relative_to(root) and (folder/'plan.json').is_file() and
            branch.get('plan')==I.sha(folder/'plan.json') and branch.get('results') and
            panel.manifest(folder/'results')==branch['results'])
        proof=root/('.receipts-experiment'+str(i+1))/'completed.json'
        if ok and (branch.get('receipt') or proof.exists()):
            try:
                receipt=P.load(proof)
                log=Path(receipt['log']).resolve()
                ok=(log.is_relative_to(proof.parent.resolve()) and I.sha(log)==receipt['log_sha']
                    and (not branch.get('receipt') or (branch['receipt']==I.sha(proof)
                         and branch['verification']==I.sha(folder/'verification.json'))))
            except (KeyError,OSError,ValueError):ok=False
        elif not proof.exists():ok=False
        check('experiment'+str(i+1),ok)
    if state.get('responses'):
        import autonomy
        resp=state['responses']
        folder=autonomy.revision_folder(root,state,resp['version'])
        check('revision'+str(resp['version']),bool((folder/'changes.json').is_file()
              and I.sha(folder/'changes.json')==resp['changes']
              and panel.manifest(folder/'snapshot')==resp['snapshot']))
    current=state.get('last_review')
    if not current and (root/'round1/frozen.json').exists():current=root/'round1'
    if current:
        folder=Path(current).resolve()
        try:
            require(folder.is_relative_to(root),'审稿回执不属于本项目')
            panel.review_chain(folder)
            check('review_chain',True)
        except (OSError,ValueError,TypeError,KeyError):
            check('review_chain',False)
    path=root/'.rpw-review-budget.json'
    records=P.load(path) if path.is_file() else {}
    kinds={key:v['kind'] for key,v in records.items()}
    for seal in panel._older_panels(root):
        kinds.setdefault(str(seal.parent),'full' if P.load(seal)['first_round'] else 'targeted')
    full=sum(k=='full' for k in kinds.values())
    used=max(len(kinds)-full,state.get('review_rounds_used',0))
    out.update(full_used=full,full_left=max(0,1-full),followups_used=used,followups_left=max(0,2-used))
    return out


def adopt(root,state):
    """Called exclusively by explicit resume, under the scheduler lock."""
    report=preview(root)
    require(not report['recheck'],'旧证据有变动，先核查 '+str(report['recheck']))
    if state.get('version')!='4.8.0':
        import professional_flow as F
        require(state['version'].startswith(('4.4.','4.5.','4.6.','4.7.')),'无法识别原项目版本，保留原状态')
        archive=root/'.rpw-history'/('before-4.8-'+I.sha(root/'autonomy.json')+'.json')
        if not archive.exists():F.save_new(archive,state)
        require(P.load(archive)==state,'旧状态归档不一致')
        state.update(previous_version=state['version'],version='4.8.0',upgrade_report=report)
    state['review_rounds_used']=max(report['followups_used'],state.get('review_rounds_used',0))
    return report


def execution_key(start,scripts,dependencies,outputs,assets):
    """Only deterministic, local runs within one step can be reused."""
    runtime=[sys.executable,sys.version,platform.platform(),str(Path.cwd()),
             sorted((d.metadata.get('Name','') or '',d.version or '')
                    for d in importlib.metadata.distributions()),
             {k:os.getenv(k) for k in ('LC_ALL','LANG','TZ','PYTHONHASHSEED','OMP_NUM_THREADS',
                                       'OPENBLAS_NUM_THREADS','PYTHONPATH','PATH')}]
    return digest([start,scripts,dependencies,outputs,list(map(str,assets)),runtime])


def reuse(folder,start,key):
    import professional_flow as F
    run=P.load(folder/'run.json')
    require(key and key==run.get('deterministic_key') and start['id']==run['step']
            and run['check']==dict(passed=True,outputs=[f['sha256'] for f in run['outputs']]),
            '已有运行与本次条件不一致，保留旧回执，按差异核查')
    for item in start['inputs']+run['files']+run['outputs']+run.get('assets',[]):F.verify(item)
    for record in run.get('native',[]):
        F.verify(record['job']['tool'])
        F.verify(record['result'])
    return dict(next='finish',discovery=run['discovery'],outputs=run['outputs'],attempt=run['attempt'],
                native=run['native'],reused=True,new_processes=0)
