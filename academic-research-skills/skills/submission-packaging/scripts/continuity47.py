"""Project-scoped, local-only continuity. Evidence may be reused, authority may not."""
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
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


def check_grant(root,entry):
    """Verify the location of the original text without copying personal messages."""
    require(entry['project']==identity(root) and type(entry['additional']) is int and entry['additional']>0,
            '须按本项目原始授权明确追加复审次数')
    parent=Path(entry['parent'])
    require(parent.is_absolute() and I.sha(parent/'frozen.json')==entry['parent_sha256'],'追加授权的前轮凭据已变')
    source=local(root,entry['source'])
    require(source.stat().st_size<=8*1024**2 and I.sha(source)==entry['sha256'],'追加授权原件发生变化')
    body=source.read_text()
    start,length=entry['offset'],entry['length']
    quote=body[start:start+length]
    require(start>=0 and quote.strip() and digest(quote)==entry['quote_sha256'] and body.count(quote)==1,
            '需能唯一定位到追加复审授权原文')


def check_renewal(root,entry):
    """A bounded installment of an existing continuing grant. Never authorize dispatch."""
    require(entry['renew'] is True and entry['additional']==1,'每次只能续一轮')
    source=local(root,entry['source']).read_text()
    start=entry['offset']
    quote=source[start:start+entry['length']].strip()
    # Never accept a positive substring cut out of a negative instruction.
    line=source[source.rfind('\n',0,start)+1:].splitlines()[0]
    require(re.search(r'增加|追加|继续|突破|extend|increase|continue',quote,re.I)
            and re.search(r'额度|复审|审稿|reviews?|rounds?|quota',quote,re.I)
            and re.search(r'直[至到].{0,32}(?:完成|达成|达到|通过|解决)|until .{0,48}(?:complete|pass|achiev|met|resolv)',quote,re.I)
            and not re.search(r'禁止|暂停|撤销|撤回|拒绝|不得|否决|仅限|最多|上限|[没未不]有?\s*(?:再|予|会|能|可|要|准|同意|允许|授权|追加|继续|增加|进行|复审)|[?？]|[\d一二三四五六七八九十两]+\s*(次|轮)|\b(?:no|not|never|stop|withdraw|revoke|only|limit|maximum|one|two|three|\d+)\b',
                              re.sub(r'(?:暂时?|先)?不要投稿|do not submit\b','',line,flags=re.I),re.I),
            '原文未明确持续授权，不能按原文续额')
    evidence=local(root,entry['evidence'])
    require(evidence.stat().st_size and I.sha(evidence)==entry['evidence_sha256'] and
            entry['evidence_sha256'] not in (entry['sha256'],entry['parent_sha256']),
            '续审须有原项目内真实且未变动的新证据')


def review_grants(root):
    folder=root/'.rpw-review-extensions'
    require(not folder.is_symlink(),'追加凭据目录不能使用链接')
    grants=[]
    for path in folder.glob('*.json'):
        require(not path.is_symlink(),'追加回执不能使用链接')
        entry=P.load(path)
        require(path.stem==digest(entry),'追加回执已改变')
        check_grant(root,entry)
        grants.append(entry)
    grants.sort(key=lambda item:item['index'])
    limit=2
    for n,entry in enumerate(grants):
        if 'renew' in entry:
            check_renewal(root,entry)
            require(n>0 and entry['used']>=limit and entry['predecessor']==digest(grants[n-1])
                    and all(entry[k]==grants[n-1][k] for k in ('source','sha256','quote_sha256'))
                    and all(g['parent']!=entry['parent'] and g.get('evidence_sha256')!=entry['evidence_sha256']
                            for g in grants[:n]),'续审凭据链不符')
        limit=max(limit,entry['used'])+entry['additional']
        require(entry['index']==n and entry['limit']==limit,'追加回执次序或额度不一致')
    return grants


def budget(root,used=0):
    import panel
    records=panel.budget_records(root)
    full=sum(row['kind']=='full' for row in records.values())
    used=max(len(records)-full,used)
    limit=panel.followup_limit(root)
    return dict(full_used=full,full_left=max(0,1-full),followups_used=used,
                followup_limit=limit,followups_left=max(0,limit-used))


def history(rounds):
    """Inventory observations across versions. No claim that a previous vote carries over."""
    full=sum(not r['targeted'] for r in rounds)
    follow=len(rounds)-full
    incomplete=sum(bool(r['missing'] or not r['sealed'] or r['errors']) for r in rounds)
    limit=2
    if rounds and rounds[-1].get('folder'):
        import panel
        root=panel._scope(Path(rounds[-1]['folder']))
        if (root/'.rpw-review-extensions').exists():
            require(all(panel._scope(Path(r['folder']))==root for r in rounds),'不得跨项目使用追加额度')
            limit=panel.followup_limit(root)
    return dict(full_used=full,followups_used=follow,full_left=max(0,1-full),
                followup_limit=limit,followups_left=max(0,limit-follow),incomplete=incomplete,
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
        out.update(budget(root))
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
    out.update(budget(root,state.get('review_rounds_used',0)))
    return out


def adopt(root,state):
    """Called exclusively by explicit resume, under the scheduler lock."""
    report=preview(root)
    require(not report['recheck'],'旧证据有变动，先核查 '+str(report['recheck']))
    if state.get('version')!='4.9.2':
        import professional_flow as F
        require(state['version'].startswith(('4.4.','4.5.','4.6.','4.7.','4.8.','4.9.0','4.9.1')),'无法识别原项目版本，保留原状态')
        archive=root/'.rpw-history'/('before-4.9.2-'+I.sha(root/'autonomy.json')+'.json')
        if not archive.exists():F.save_new(archive,state)
        require(P.load(archive)==state,'旧状态归档不一致')
        state.update(previous_version=state['version'],version='4.9.2',upgrade_report=report)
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
