#!/usr/bin/env python3
"""Project entry point. The phase file owns both stage state and the V4 graph."""
import argparse,zipfile
import control46
import hashlib
import scientific_story as Story
import publication_check as Publication
import repair
import discovery as Discovery
import software_evidence as Software
import fcntl
from contextlib import contextmanager
import json
import sys
import uuid
from pathlib import Path

import capabilities as C
import professional_flow as F
import phase_control as P
import workgraph as G
import research_router as R
import local_data as D

BASE = Path(__file__).resolve().parents[1]
INDEX = C.load(C.index_path())
RULES = C.load(BASE/'assets/routes-v4.json')
CACHE = Path.home()/'.codex/academic-research-source-cache'
EXEC = {'data-preparation','analysis-execution','robustness-reproducibility','scientific-visualization','workbench'}
ENTRY = 'python3 "$HOME/.agents/skills/research-paper-workflow/scripts/workflow.py"'
MARK = '<!-- research-workflow-v4 -->'
END = '<!-- /research-workflow-v4 -->'
META = '.research-v4'
FULL = 'research-intake topic-novelty literature-discovery research-design data-discovery data-preparation analysis-execution robustness-reproducibility scientific-visualization manuscript-writing citation-audit manuscript-review final-expression'.split()
DEPS = {
 'topic-novelty':['research-intake','literature-discovery'],
 'research-design':['topic-novelty','ethics-protocol'],
 'data-preparation':['data-discovery','research-design'],
 'analysis-execution':['data-preparation','research-design'],
 'robustness-reproducibility':['analysis-execution'],
 'scientific-visualization':['analysis-execution','robustness-reproducibility'],
 'manuscript-writing':['analysis-execution','robustness-reproducibility','scientific-visualization','paper-deep-reading'],
 'citation-audit':['manuscript-writing'],'manuscript-review':['manuscript-writing','citation-audit'],
 'final-expression':['manuscript-review','manuscript-writing'],
 'submission-packaging':['journal-intelligence','final-expression','citation-audit','manuscript-review'],
 'presentation':['manuscript-writing','scientific-visualization']
}

STAGE = {
    **dict.fromkeys(['research-intake','topic-novelty','literature-discovery'],'feasibility'),
    'research-design':'design',
    'data-discovery':'data','data-preparation':'data',
    **dict.fromkeys(['analysis-execution','robustness-reproducibility','scientific-visualization'],'research'),
    **dict.fromkeys(['manuscript-writing','citation-audit','manuscript-review','final-expression'],'manuscript')
}

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def locate(root):
    for p in [root,*root.parents]:
        if (p/META/'project.json').is_file():
            return p
        if (p/'.git').exists():
            break
    return None

def graph(steps):
    require(steps and set(steps)<=RULES.keys(),'请选择有效路径，运行 routes')
    tasks=[dict(id=k,depends_on=[d for d in DEPS.get(k,[]) if d in steps]) for k in steps]
    g=dict(schema_version='workgraph-1',revision=0,tasks=tasks)
    G.topology(g)
    return g

def hook(root):
    path=root/'AGENTS.override.md'
    if not path.is_file() or not path.stat().st_size:
        path=root/'AGENTS.md'
    require(not path.is_symlink(),'项目指令是符号链接，请检查')
    old=path.read_text() if path.exists() else ''
    if MARK not in old:
        with path.open('a') as f:
            f.write('\n'+MARK+'\n本论文项目首次响应研究任务前运行 '+ENTRY+' status 。读取返回的总控及下一步指引，沿用原问题、预算及暂停。只交付通过 workflow.py check 的步骤，失败自主修复。维护、非研究请求不启动研究。\n'+END+'\n')
    return path.name

def init(root,a):
    require(not (root/META/'project.json').is_symlink(),'项目指针不能为链接')
    require(root not in (Path.home(),Path('/')) and root.is_dir(),'请指定单篇论文目录')
    parent_ref=None
    if getattr(a,'parent_project',None):
        parent=locate(Path(a.parent_project).resolve())
        require(parent and not root.is_relative_to(parent) and not parent.is_relative_to(root),'独立核验须使用不同持久目录')
        meta=parent/META/'project.json'
        parent_ref=dict(id=C.load(meta)['id'],project=F.ref(meta))
    prior=locate(root)
    if prior and prior!=root:
        route=control46.resume_info(prior,a.steps)
        if getattr(a,'resume_existing',False):return route
        suggestion=prior.parent/(root.name+'-流程-'+hashlib.sha256(str(root).encode()).hexdigest()[:8])
        raise ValueError('检测到上级项目 '+str(prior)+'。续作指引 '+json.dumps(route,ensure_ascii=False)+'。独立修订副本请将 --root 指向持久目录 '+str(suggestion)+'，不要在系统临时目录保存回执。')
    require(not prior,'已有项目，请 status 续作')
    folder=root/META
    require(not folder.is_symlink(),'项目目录不能是链接')
    folder.mkdir(exist_ok=True,mode=0o700)
    with P.locked(folder/'project.json'):
        require(not locate(root),'并发初始化，请恢复')
        path=G.resolve(root,a.adopt or META+'/phase.json')
        if not a.adopt:
            require(not path.exists() and not list(root.glob('phase.json')) and not list(root.glob('*/phase.json')),'发现旧状态，请核实后 --adopt')
        steps=a.steps or (FULL if a.full else [])
        g=graph(steps)
        with P.locked(path):
            if a.adopt:
                state=P.load(path)
                require(state.get('schema_version')=='research-phase-1' and not state.get('v4'),'无效或已接入')
                F.save_new(folder/'before-v4.json',state)
            else:
                state=P.init('full' if a.full else 'focused',a.goal or '',autonomous_plan=True,
                             workflow='local-data' if a.local_data else 'general',alignment=a.full)
            g['legacy']=[x['step_id'] for x in state.get('professional_pending',[]) if x['status']!='cancelled']
            state.update(v4=g,workflow_version='4.9.2')
            if parent_ref:state['parent_project']=parent_ref
            name=hook(root)
            P.save(path,state)
            P.save(folder/'project.json',dict(id=state['id'],phase=str(path.relative_to(root)),instructions=name))
    return status(path,state)

def skill(k):
    name=k if k not in ('workbench','presentation','final-expression') else 'research-paper-workflow'
    p=BASE.parent/name/'SKILL.md'
    if not p.exists():
        p=BASE/'skills'/name/'SKILL.md'
    if not p.exists() and BASE.name=='common' and BASE.parent.name=='src':
        p=BASE.parents[1]/'skills'/name/'SKILL.md'
    if not p.exists() and BASE.name==k:
        p=BASE/'SKILL.md'
    return p

def verify_skill(ref):
    # Preserve an unchanged professional receipt across a version-only entry bump.
    path=Path(ref['path'])
    body=path.read_bytes()
    if hashlib.sha256(body).hexdigest()==ref['sha256']:
        return
    # Accept only an exact prior release hash with identical entry content.
    releases=['4.0.0','4.1.0','4.2.0','4.3.0']+[f'4.4.{n}' for n in range(13)]+['4.5.0','4.5.1','4.5.2','4.5.3','4.5.4','4.5.5','4.5.6','4.6.0','4.6.1','4.6.2','4.7.0','4.8.0','4.9.0','4.9.1','4.9.2']
    if path.parent.name=='research-paper-workflow' and ref['sha256'] in {'000d9a784f07ae2deff54c71fc5cee7c9521bda50a86ba7eb882d10475f98cd8','3a12a29e71c380c8b9c651631b3cb32f2819496a97f07c604b0bb91bf52c92a5','6ba7caff72a4bfc1cde72670aa63478d7c2d95bfe6da26da0ef460fac76e0f49','70d6db2fbdd5c52e132226b8b59ffa0fe754e9df8ac26eb659f5b1dfc4ec78c6','4d29adf53ed571cd62c70bf5e10ebeca3ebc86234edc8fc0c0921caf07c3d2af','0c33f9adf4b5c81a8b293c1fea3dbc30eec4b593bc7ed9fe9637e89ec27d40d7',
            '09c6d025f337e9a8d9234c162545f61fa6b8202bba5700141e950efefbcb227a',
            '0525a64d9f430284437fe100d401d7c21e2a871bc7a2aa3270898a3e4687f833'} and hashlib.sha256(body).hexdigest() in {
            '09c6d025f337e9a8d9234c162545f61fa6b8202bba5700141e950efefbcb227a',
            '416463c9d7fb52a8a06ba47017367eac4d9c35b5a4076361d8e18a529de08244',
            '7086f46f65c9c1a6919c7b6932fca3b6eb492eb29e5250c87f3eca06d0e9001b',
            '78437ec8ed9efce44935370abb814f351c68b502329df2cce7dcf280a32f9bd6',
            '4a4d889c48563f2c0696e64af20d8d685b1a5d15197e345ce9cdecf9a01759e9',
            '350a4ad94993d6e4acdcf7c7d4e03c7938e855d0b5bf9e8a476823da84e64202',
            'fc204e903385c0433a5964ee88838bb7eba30341cf0a5f80bd3144814ae89645'}:
        # Preserve the archived technical check only. No current acceptance is inferred.
        return
    current=f'version: "{releases[-1]}"'.encode()
    for release in releases[:-1]:
        old=body.replace(current,f'version: "{release}"'.encode(),1)
        if hashlib.sha256(old).hexdigest()==ref['sha256']:return
    require(False,'专业入口已更新，保留旧稿并复核')

def verify_step(start,outputs,report):
    """Called on finish AND on every historical re-check. No self-reported execution."""
    v=start['v4']
    verify_skill(v['skill'])
    F.verify(v['role'])
    work=C.load(report)
    actions=work['actions']
    require({x.get('item') for x in actions}==set(RULES[start['capability']]),'缺必做项或未知项')
    require(len({x['applied'].strip() for x in actions})>=2,'逐条说明落实情况')
    require(len(str(work.get('review','')).strip())>=8 and isinstance(work.get('review'),str),'需独立核对结论及限制')
    for r in v['parents']:
        F.verify(r)
        done=C.load(r['path'])
        parent=C.load(Path(r['path']).with_name('begin.json'))
        require(done['step_id']==parent['id'],'上游身份不匹配')
        for output in done['outputs']:
            F.verify(output)
        F.require_current(P.load(start['phase']['path']),parent)
    if v.get('extension'):
        F.verify(v['extension'])
        ext=C.load(v['extension']['path'])
        require(all(isinstance(ext.get(i),str) and len(ext[i].strip())>=4 for i in ('gap','source','equivalence')),'需能力缺口、来源与等效性标准')
        require(set(ext['examined'])==set(v['candidates']),'未覆盖候选来源')
        for uid,quote in ext['examined'].items():
            entry=C.entry(INDEX,uid)
            source=C.prepare(entry,v['cache'])
            require(len(quote.strip())>=8 and quote in Path(source['entry']).read_text(),'缺候选原文依据')
        F.verify(ext['implementation'])
    if v.get('profile'):
        F.verify(v['profile'])
    if not v['execution']:
        require(not work.get('functions_run'),'指引型不能自报运行')
        return {}
    run=C.load(Path(v['dir'])/'run.json')
    if v.get('native'):
        require(run.get('native') and len(run['native'])==len(v['native']),'缺少仓库原生运行记录')
        for job,record in zip(v['native'],run['native']):
            require(record['job']==job and record['exit']==0,'仓库调用与计划不一致')
            F.verify(job['tool'])
            F.verify(record['result'])
            validate_profile(record['result']['path'])
    require(run['step']==start['id'] and run['outputs']==[F.ref(p) for p in outputs],'执行结果与交付不一致')
    for r in run['files']:
        F.verify(r)
    require(run['check']=={'passed':True,'outputs':[r['sha256'] for r in run['outputs']]},'复核不匹配')
    return F.ref(Path(v['dir'])/'run.json')

def assess(state):
    order,by=G.topology(state['v4'])
    result={}
    for k in order:
        t=by[k]
        if any(result[d]!='verified' for d in t['depends_on']):
            result[k]='blocked'
            continue
        if not t.get('dir'):
            result[k]='ready'
            continue
        folder=Path(t['dir'])
        try:
            start=C.load(folder/'begin.json')
            F.validate_start(INDEX,start,False)
            F.require_current(state,start)
            verify_skill(start['v4']['skill'])
            F.verify(start['v4']['role'])
            require(start['v4']['parents']==[F.ref(Path(by[d]['dir'])/'finish.json') for d in t['depends_on']],'上游已变更')
            if not (folder/'finish.json').exists():
                result[k]='running'
                continue
            done=C.load(folder/'finish.json')
            F.check(INDEX,start,done)
            if done.get('story',{}).get('verdict')=='revise' or done.get('publication',{}).get('clear') is False:
                result[k]='needs_revision'
                continue
            result[k]='verified' if start['purpose']=='formal' else 'diagnostic'
        except (OSError,ValueError,KeyError,TypeError) as e:
            result[k]='stale: '+str(e)
    return result

def status(path,state):
    rows=assess(state)
    allowed=P.guard(state)['allowed']
    active=[k for k,v in rows.items() if v in ('ready','running') or v.startswith('stale')]
    if state['workflow']=='local-data':
        active=[k for k in active if STAGE.get(k,state['stage'])==state['stage']]
    pending=[r for r in state['professional_pending'] if r['stage']==state['stage'] and r['status']=='completed']
    pairs=[['--professional-started',r['started'],'--professional-finished',r['finished']] for r in pending]
    queue=repair.tasks(state) if 'v4' in state else []
    if queue and not allowed and state['status']=='active' and state.get('budget_authority')=='agent' and set(P.guard(state)['reasons'])=={'stage_reassessment_required'}:
        active=['repairs']
    if allowed:
        active.extend('repair:'+item['role'] for item in queue if 'repair:'+item['role'] not in active)
    return dict(progress=control46.state_summary(state),verification=str(BASE/'references/verification46.md'),
                project_link=state.get('parent_project'),acceptance='交付请运行 deliver，步骤完成不代表可投',
                repairs=queue,phase=str(path),goal=state['objective'],stage=state['stage'],status=state['status'],
                guard=P.guard(state),controller=str(skill('research-paper-workflow')),
                steps=rows,next=active if allowed or active==['repairs'] else [],stage_receipts=pairs,
                instruction=state['latest_instruction'],deadline=state['project_deadline'],
                manual=str(BASE/'references/mandatory-professional-flow.md'),
                receipts={t['id']:t['dir'] for t in state['v4']['tasks'] if t.get('dir')},
                legacy_review=state['v4'].get('legacy',[]))

def start_step(root,path,state,t,a):
    k=t['id']
    route=INDEX['professional_routes'][k]
    choices=[route['primary']]+route.get('alternatives',[])
    cache=Path(a.cache).resolve() if a.cache else CACHE
    parents=[F.ref(Path(x['dir'])/'finish.json') for d in t['depends_on'] for x in state['v4']['tasks'] if x['id']==d]
    inputs=list(a.input or [])
    for r in parents:
        inputs.extend(x['path'] for x in C.load(r['path'])['outputs'])
    require(inputs and a.task,'请提供 --task 请求文件和 --input 真实材料')
    profile=C.load(a.profile) if a.profile else {}
    if profile:
        R.route(profile)
    text_only=bool(profile and R.evidence_permits_nonnumeric(profile) and k in {'analysis-execution','robustness-reproducibility','data-preparation'})
    preferred=a.source or route.get('profiles',{}).get(state['scope'])
    if preferred:
        require(preferred in choices,'指定入口不适配')
        choices=[preferred]+[x for x in choices if x!=preferred]
    errors={}
    for uid in ([a.source] if a.source else choices):
        try:
            start=F.begin(INDEX,k,a.task,list(dict.fromkeys(inputs)),cache,uid,a.network,path,
                          purpose='diagnostic' if a.diagnostic else 'formal',question_ids=a.question,experiment_ids=a.experiment)
            break
        except (C.CapabilityError,OSError) as e:
            errors[uid]=str(e)
    else:
        raise ValueError('恢复固定版本依赖后重试 '+str(errors))
    folder=root/META/start['id']
    role=skill(k).parent/'references/role-v4.md'

    spec=dict(dir=str(folder),parents=parents,skill=F.ref(skill(k)),role=F.ref(role),cache=str(cache),candidates=choices,
              errors=errors,execution=(k in EXEC and not text_only) or bool(a.execute or a.extension))
    if a.profile:
        spec['profile']=F.ref(a.profile)
    if text_only:
        require(a.source or a.extension,'非数值研究需指定匹配入口并核对适用边界')
    if a.extension:
        spec['extension']=F.ref(a.extension)
    if k=='data-preparation' and uid=='kdense-eda' and spec['execution'] and not a.extension:
        script=Path(start['source']['entry']).parent/'scripts/tabular_profile.py'
        spec['native']=[dict(tool=F.ref(script),input=r) for r in start['inputs']
                        if Path(r['path']).suffix.lower() in ('.csv','.tsv') and Path(r['path']).stat().st_size<=512*1024*1024]
    story=Story.bind(start,a.excerpt)
    if story:
        spec['story']=story
    discovery=Discovery.setup(root,start,a)
    if discovery:
        spec['discovery']=discovery
        discovery['availability']=Software.metadata(discovery['links'],a.network and discovery['software'])
    start['v4']=spec
    folder.mkdir()
    P.register_professional(state,start,folder/'begin.json')

    t['dir']=str(folder)
    entry=C.entry(INDEX,start['source']['id'])
    template=dict(step_id=start['id'],scope='requested_step',omitted_required_work=[],review='',
                  actions=[dict(item=i,source_file=entry['entry'],source_excerpt='',applied='',output='',output_excerpt='') for i in RULES[k]])
    if story:
        template['story']=Story.template(k,a.excerpt)
    import science46
    science46.attach_template(start,template,force=getattr(a,'science',False))
    hints=Discovery.create(start,template)
    hints['verification']=str(BASE/'references/verification46.md')
    hints.update(Publication.prepare(start,a,template))
    import native_dispatch as N
    hints['upstream']=N.attach(start,a.network)
    F.save_new(folder/'begin.json',start)
    P.save(folder/'work.json',template)
    return dict(step=k,story_guide=str(Story.GUIDE) if story else None,native=spec.get('native',[]),skill=spec['skill']['path'],role=str(role),source=start['source']['entry'],repo=entry['repository'],
                revision=entry['commit'],support=[r['path'] for r in entry['required_files']],fallback=errors,
                required=start['required_work'],boundary=start['boundary'],items=RULES[k],report=str(folder/'work.json'),**hints,
                next='run' if spec['execution'] else 'finish')

def validate_profile(log):
    result=C.load(log)['analysis']
    require(result['column_count']>0 and result['rows_scanned']>=0 and
            len(result['columns'])==result['column_count'],'原生表格画像不完整')

def native_profiles(path,start,attempt):
    import native_dispatch as N
    prior=N.profile_records(start)
    if prior is not None:return prior
    records=[]
    for i,job in enumerate(start['v4'].get('native',[])):
        F.verify(job['tool'])
        F.verify(job['input'])
        src=Path(job['input']['path'])
        log=attempt/f'upstream-{i}.json'
        cmd=[sys.executable,'-B',job['tool']['path'],str(src),'--root',str(src.parent)]
        process=P.run(path,cmd,log,start['capability'],start['id'],professional_start=start)
        require(process['returncode']==0 and not process['stop_reasons'],'原仓库程序失败，检查输入、依赖和日志 '+str(log))
        validate_profile(log)
        records.append(dict(job=job,command=cmd,exit=0,result=F.ref(log)))
    return records

def execute(path,start,a):
    folder=Path(start['v4']['dir'])
    with P.locked(folder/'execution'):
        return _execute(path,start,a)

def _execute(path,start,a):
    v=start['v4']
    D.gate(P.load(path),start['capability'],refresh=start['capability']=='analysis-execution',
           purpose=start['purpose'],inputs=start['inputs'])
    require(v['execution'] and a.script and a.verify and a.output,'需要可执行步骤、--script、--verify、--output')
    folder=Path(v['dir'])
    scripts=[F.ref(a.script),F.ref(a.verify)]
    dependencies=[F.ref(p) for p in (a.dependency or [])]
    assets=[Path(p).resolve() for p in (a.asset or [])]
    require(scripts[0]['sha256']!=scripts[1]['sha256'],'复核程序应独立')
    if v.get('extension'):
        F.verify(v['extension'])
        require(C.load(v['extension']['path'])['implementation']==scripts[0],'实际执行必须使用所登记扩展')
    outputs=[str(Path(p).resolve()) for p in a.output]
    import continuity47
    key=None
    if getattr(a,'deterministic',False):
        require(start['capability'] in ('data-preparation','analysis-execution','robustness-reproducibility')
                and not getattr(a,'network',False) and not v.get('publication'),
                '仅限确定性本地计算')
        key=continuity47.execution_key(start,scripts,dependencies,outputs,assets)
    if (folder/'run.json').exists():return continuity47.reuse(folder,start,key)
    require(not any(p.exists() for p in assets),'附带产物必须是本次运行新建文件')
    require(len(set(outputs))==len(outputs) and all(not Path(p).exists() for p in outputs),'请使用全新输出路径')
    inputs=[x['path'] for x in start['inputs']]
    attempt=folder/uuid.uuid4().hex
    attempt.mkdir()
    native=native_profiles(path,start,attempt)
    refs=scripts+dependencies
    for i,script in enumerate(scripts):
        F.validate_start(INDEX,start)
        F.verify(script)
        log=attempt/('verify.log' if i else 'execute.log')
        cmd=[sys.executable,script['path'],*inputs,'--outputs',*outputs]
        P.save(attempt/('verify.json' if i else 'execute.json'),cmd)
        record=P.run(path,cmd,log,start['capability'],start['id'],professional_start=start)
        require(record['returncode']==0 and not record['stop_reasons'],'执行失败，请检查 '+str(log))
        if not i:
            snapshots=[F.ref(p) for p in outputs]
            generated=[F.ref(p) for p in assets]
            refs.extend(generated)
            require(not {r['sha256'] for r in snapshots}.intersection(r['sha256'] for r in start['inputs']),'不能直接复制输入')
        else:
            check=C.load(log)
            require(check==dict(passed=True,outputs=[r['sha256'] for r in snapshots]) and check['passed'] is True,'复核未通过或输出摘要不一致')
        if log.stat().st_size:
            refs.append(F.ref(log))
        refs.append(F.ref(attempt/('verify.json' if i else 'execute.json')))
    for r in snapshots+refs:
        F.verify(r)
    F.validate_start(INDEX,start)
    discovery=Discovery.refresh(start,snapshots,attempt)
    F.save_new(folder/'run.json',dict(step=start['id'],attempt=str(attempt),deterministic_key=key,discovery=discovery,files=refs,outputs=snapshots,check=check,native=native,dependencies=dependencies,assets=generated))
    return dict(next='finish',reused=False,discovery=discovery,outputs=snapshots,attempt=str(attempt),native=native)

@contextmanager
def inspect_lock(path):
    # Readers must also work in a read-only Codex session. Phase writes are atomic.
    lock=path.with_name(path.name+'.lock')
    if not lock.exists():
        yield
        return
    with lock.open('rb') as f:
        fcntl.flock(f,fcntl.LOCK_SH)
        yield

def main(a):
    if getattr(a,'final_scope',False):
        require(a.op in ('auto','recheck','resume'),'--final-scope 只用于已要求的终稿验收')
    if getattr(a,'academic_only',False):
        require(a.op=='recheck' and a.final_scope,
                '--academic-only 只用于有授权的学术整稿复审')
    if a.op=='blind-revision':
        import blind_revision
        return blind_revision.run(a)
    if a.op=='extend-review':
        import panel
        require(a.panel_root and a.manifest,'缺冻结前轮和授权清单')
        return panel.extend_review(Path(a.root).resolve(),Path(a.panel_root).resolve(),C.load(a.manifest))
    if a.op=='recover-seat':
        import seat_recovery
        require(a.panel_root and a.step and a.snapshot and a.attempt,
                '需 --panel-root 原轮、席位、--snapshot 受审净稿和 --attempt 失败记录编号')
        return seat_recovery.recover(a.panel_root,a.step,a.snapshot,a.attempt,execute=a.execute)
    if a.op=='review-link':
        import review_link
        require(a.manifest,'需提供交付清单')
        return review_link.linked(C.load(a.manifest))
    if a.op=='repository-audit':
        import repository48
        require(a.manifest,'需提供项目范围与阶段清单')
        return repository48.audit(C.load(a.manifest))
    if a.op=='package-inventory':
        import assurance48
        require(a.manifest,'需提供 archive 与 paper')
        spec=C.load(a.manifest)
        return assurance48.inventory(spec['archive'],F.ref(spec['paper'])['sha256'])
    if a.op=='consistency':
        import research47
        require(a.manifest and a.root,'需指定材料目录及独立的一致性清单')
        return research47.compare(a.root,C.load(a.manifest))
    if a.op in ('continuity','record-confirmations'):
        import continuity47
        root=Path(a.root).resolve()
        if a.op=='record-confirmations':
            require(a.manifest,'缺本地作者事实清单')
            continuity47.confirmations(root,C.load(a.manifest))
        return continuity47.preview(root)
    if a.op=='review-status':
        import review_status
        require(a.manifest,'provide a local manifest')
        spec=C.load(a.manifest)
        require(isinstance(spec,dict) and spec,'empty review manifest')
        return review_status.inspect(spec)
    if a.op=='deliver':
        import delivery46
        return delivery46.cli(a)
    if a.op=='sequence':
        require(a.manifest and a.destination,'必需 --manifest 和新建 --destination')
        return control46.run_sequence(a.manifest,a.destination,Path(__file__).resolve())
    if a.op=='support-anchors':
        import citation46
        require(a.manifest,'提供 --manifest references.json')
        return citation46.anchors(C.load(a.manifest))
    if a.op=='native-prepare':
        import native_dispatch as N
        return N.prepare(a.cache or CACHE,a.network)
    if a.op in ('native-run','native-check'):
        import native_dispatch as N
        require(a.destination and a.input,'需 --destination 新目录与 --input')
        role=a.step or 'paper-audit'
        require(role=='paper-audit' or role in RULES,'未知专业步骤')
        dest=Path(a.destination).resolve()
        cache=a.cache or CACHE
        r=N.dispatch(role,a.input,dest,cache,network=a.network,reuse=F.ref(a.reuse_native) if getattr(a,"reuse_native",None) else None) if a.op=='native-run' else F.ref(dest/'native.json')
        bound=None
        if a.op=='native-check' and C.load(r['path']).get('step') is not None:
            import assurance48
            bound,cache=assurance48.registered(a.root,dest,role,a.input)
        report=N.verify(r,role,a.input,step=bound,cache=cache)
        require(report['calls'],'没有适用的原生任务，不能计为实际执行')
        return dict(receipt=r,**report)
    if a.op=="probe":
        import supervision
        return supervision.probe(a)
    if a.op in ('supervise','archive','check-archive'):
        import supervision as S
        if a.op=='supervise':return S.monitor(a)
        require(a.destination,'缺 --destination 归档目录')
        if a.op=='archive':return S.bundle(a.root,a.destination,a.dependency or [])
        return S.audit_bundle(a.destination)
    if a.op in ('auto','watch','tick','pause','resume','unwatch'):
        import autonomy
        return autonomy.dispatch(a)
    if a.op=='status' and (Path(a.root)/'autonomy.json').is_file():
        import autonomy
        root=Path(a.root).resolve()
        s=P.load(root/'autonomy.json')
        return dict(status=s['status'],stage=s['stage'],goal=s['goal'],next=autonomy.next_actions(root,s),
                    last_error=s.get('last_error'),reason=autonomy.stop(root,s) or s.get('release_hold',{}).get('reason'),unresolved=s['unresolved'])
    if a.op=='recheck':
        import panel
        require(a.snapshot and a.panel_root,'提供 --snapshot、--panel-root 最近冻结目录')
        parent=Path(a.panel_root).resolve()
        if not a.assignments and getattr(a,'final_scope',False):
            return panel.complete_same_version(parent,a.snapshot,a.root,authorized=True,parallel=a.parallel,academic_only=getattr(a,'academic_only',False))
        require(a.assignments,'普通复审须有 --assignments 问题清单')
        chain=panel.review_chain(parent)
        target=P.load(a.assignments)
        require(isinstance(target,dict) and target and all(k in chain['roles'] and v for k,v in target.items()),'按原席位提供非空复审输入')
        root=Path(a.root).resolve()
        require(str(root) not in chain['rounds'] and not root.is_relative_to(Path(a.snapshot).resolve())
                and not any(root.is_relative_to(Path(p)) or Path(p).is_relative_to(root) for p in chain['rounds']),
                '复审目录须独立于原链及快照')
        owner=next((p for p in (root,*root.parents) if (p/'autonomy.json').exists()
                    or (p/'.research-v4/project.json').exists()),None)
        require(owner is None or owner==panel._scope(parent),'复审目录属于其他项目')
        require(not panel.final_scope(target),'终稿范围由 --final-scope 明确指定')
        root.mkdir(exist_ok=True,parents=True)
        source=Path(a.assignments).resolve()
        if getattr(a,'final_scope',False):
            target=panel.for_acceptance(target,panel.manifest(Path(a.snapshot)),academic_only=getattr(a,'academic_only',False))
            source=root/'acceptance-target.json'
            if source.exists():require(P.load(source)==target,'验收目标已经改变')
            else:F.save_new(source,target)
        mapping=dict(parent=str(parent),seal=F.ref(parent/'frozen.json'),source=F.ref(source))
        marker=root/'review-lineage.json'
        if marker.exists():require(P.load(marker)==mapping,'复审依据变更，请新建复审版本')
        else:F.save_new(marker,mapping)
        result=panel.review(Path(a.snapshot),root,parallel=a.parallel,target=target)
        panel.review_chain(root)
        import review46
        result['review_status']=review46.summarize(list(reversed(chain['rounds']))+[root],Path(a.snapshot)/'paper.docx')
        return result
    if a.op=='panel':
        import panel
        require(a.snapshot,'需指定 --snapshot 隔离净稿目录')
        return panel.review(Path(a.snapshot),Path(a.root),parallel=a.parallel)
    if a.op=='grant':
        import research_commitment as R
        root=locate(Path(a.root).resolve())
        require(root and a.task and a.authority_quote,'需原始授权请求和逐字引文')
        phase=G.resolve(root,C.load(root/META/'project.json')['phase'])
        with P.locked(phase):
            state=P.load(phase)
            require(state['scope']=='full' and P.guard(state)['allowed'],'仅活跃完整研究可登记自主探索')
            request,quote=R._request(root,a.task,a.authority_quote)
            state['exploration_grant']=dict(phase=state['id'],request=request,quote=quote,allow_pivot=True)
            P.save(phase,state)
        return dict(granted=True,external_actions=False)
    if a.op=='repairs':
        root=locate(Path(a.root).resolve())
        require(root,'未定位项目')
        phase=G.resolve(root,C.load(root/META/'project.json')['phase'])
        with P.locked(phase):
            state=P.load(phase)
            queue=repair.tasks(state)
            log=root/META/('repair-'+uuid.uuid4().hex+'.json')
            P.save(log,dict(version='4.9.2',phase=state['id'],queue=queue))
            if queue and state['status']=='active' and state.get('budget_authority')=='agent' and set(P.guard(state)['reasons'])=={'stage_reassessment_required'}:
                P.reassess(state,str(log),str(root),queue[0]['action'],minutes=45)
                P.save(phase,state)
        return dict(queue=str(log),tasks=len(queue),next='按每项依据修复，reset 受影响步骤并复审')
    result=dispatch(a)
    spec=result.get('publication',{})
    if a.op in ('begin','lookup') and 'rules_file' in spec:
        start=C.load(Path(spec['rules_file']).parent/'begin.json')
        result['official_pages']=Publication.fetch_rules(start)
    if a.op in ('begin','lookup') and 'ledger' in spec:
        start=C.load(Path(spec['ledger']).parent/'begin.json')
        result['audit_file']=Publication.lookup(start)
    return result

def dispatch(a):
    root=Path(a.root).resolve()
    if a.op=='routes':
        return {k:[r['primary'],*r.get('alternatives',[]),RULES[k]] for k,r in INDEX['professional_routes'].items()}
    if a.op=='init':
        return init(root,a)
    root=locate(root)
    require(root,'未启用论文项目。维护任务到此停止，论文任务先 init')
    meta=C.load(root/META/'project.json')
    path=G.resolve(root,meta['phase'])
    with (inspect_lock(path) if a.op in {"status","check"} else P.locked(path)):
        state=P.load(path)
        require(meta['id']==state['id'],'状态与项目不一致')
        if a.op=='status':
            return status(path,state)
        rows=assess(state)
        if a.op=='check':
            if not a.step and state['scope']=='full':
                require(state['stage']=='delivery','全稿交付须先通过阶段出口')
                D.stage_exit(state,'completed')
            require(state['status']!='paused','已暂停，使用 status 查看历史状态')
            names=[a.step] if a.step else list(rows)
            require(all(rows.get(k)=='verified' for k in names),'未通过 '+str(rows))
            stories={}
            for t in state['v4']['tasks']:
                if t['id'] in names and t['id'] in Story.ROLES:
                    stories[t['id']]=C.load(Path(t['dir'])/'finish.json')['story']
            discovery={t['id']:C.load(Path(t['dir'])/'finish.json').get('discovery') for t in state['v4']['tasks'] if t['id'] in names and t['id'] in Discovery.ROLES}
            return dict(verified=names,story=stories,discovery=discovery,scientific_validity_certified=False,stage=state['stage'],phase_status=state['status'])
        require(P.guard(state)['allowed'],'已暂停、结束或预算需要复评，查看 status')
        g=state['v4']
        if a.op=='add':
            require(a.steps,'缺少 --steps')
            for t in g['tasks']:
                if t.get('dir') and C.load(Path(t['dir'])/'begin.json')['v4'].get('story',{}).get('excerpt'):
                    raise ValueError('局部稿不能作为全稿前置步骤，先 reset 局部步骤')
            added=graph(list(rows)+a.steps)
            for item in added['tasks']:
                if item['id'] not in rows:
                    g['tasks'].append(item)
                else:
                    next(t for t in g['tasks'] if t['id']==item['id'])['depends_on']=item['depends_on']
            g['revision']+=1
            P.save(path,state)
            return status(path,state)
        require(a.step in rows,'未计划此步骤，先 add --steps')
        t=next(x for x in g['tasks'] if x['id']==a.step)
        if a.op=='reset':
            require(a.reason and t.get('dir') and not state['owned_processes'],'需说明 --reason，且不能中断正在运行的程序')
            old=t.pop('dir')
            t.setdefault('history',[]).append(dict(dir=old,reason=a.reason))
            for x in state['professional_pending']:
                if x['step_id']==Path(old).name:
                    x.update(status='cancelled',reason=a.reason)
            result=dict(retry=a.step,previous=old)
        elif a.op=='begin':
            require(rows[a.step]=='ready','请恢复当前步骤或先完成依赖 '+str(rows))
            if state['workflow']=='local-data' and not a.diagnostic:
                require(STAGE.get(a.step,state['stage'])==state['stage'],'先核对 status 的当前阶段与 next')
            result=start_step(root,path,state,t,a)
        else:
            require(rows[a.step]=='running','步骤未启动或已失效 '+str(rows))
            folder=Path(t['dir'])
            start=C.load(folder/'begin.json')
            if a.op=='lookup':
                return dict(publication=start['v4'].get('publication',{}))
            if a.op=='finish':
                D.gate(state,start['capability'],purpose=start['purpose'],inputs=start['inputs'])
                done=F.finish(INDEX,start,a.output or [],a.report or folder/'work.json','adapted_in_host')
                F.check(INDEX,start,done)
                P.register_completion(state,start,folder/'finish.json')
                F.save_new(folder/'finish.json',done)
                result=dict(finished=str(folder/'finish.json'),purpose=start['purpose'],next='check')
                if 'science' in done:result['science']=done['science']
                if 'publication' in done:
                    result['publication']=done['publication']
                    if not done['publication']['clear']:
                        result['next']='核查报告已保存，存在未解决问题，不能投稿'
                if 'story' in done:
                    result['story']=done['story']
                    if done['story']['verdict']=='revise':
                        result['next']='退修。交付审查意见，完整研究先修稿再审，不得直接润色'
            else:
                require(a.op in ('run','reproduce'),'未知命令')
                F.validate_start(INDEX,start)
        if a.op not in ('run','reproduce'):
            g['revision']+=1
            P.save(path,state)
            return result
    if a.op=='reproduce':
        return Software.run(path,start,a)
    return execute(path,start,a)

def parse(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('op',choices='blind-revision extend-review recover-seat review-link repository-audit package-inventory consistency continuity record-confirmations review-status deliver sequence support-anchors native-prepare native-run native-check probe supervise archive check-archive auto panel recheck tick watch unwatch pause resume grant repairs routes init status add begin lookup run reproduce finish check reset'.split())
    p.add_argument('step',nargs='?')
    p.add_argument('--root',default='.')
    p.add_argument('--manifest')
    p.add_argument('--science',action='store_true')
    p.add_argument('--deterministic',action='store_true')
    p.add_argument('--reuse-native')
    p.add_argument('--parent-project')
    p.add_argument('--resume-existing',action='store_true')
    p.add_argument('--phase-root')
    p.add_argument('--panel-root')
    p.add_argument('--assignments')
    p.add_argument('--destination')
    p.add_argument('--dependency',action='append')
    p.add_argument('--asset',action='append')
    p.add_argument('--snapshot')
    p.add_argument('--authority-quote')
    p.add_argument('--parallel',type=int,default=3)
    p.add_argument('--minutes',type=float)
    p.add_argument('--once',action='store_true')
    p.add_argument('--watch',action='store_true')
    p.add_argument('--final-scope',action='store_true')
    p.add_argument('--academic-only',action='store_true')
    p.add_argument('--attempt')
    for name in 'goal adopt task cache script verify report reason extension profile source excerpt repository columns entry arguments paper bibliography-cache'.split():
        p.add_argument('--'+name)
    for name in 'full network execute diagnostic local-data software offline'.split():
        p.add_argument('--'+name,action='store_true')
    for name in 'input output question experiment official mutate'.split():
        p.add_argument('--'+name,action='append')
    p.add_argument('--cutoff',action='append',type=float)
    p.add_argument('--steps',nargs='+',choices=list(RULES))
    return p.parse_args(argv)

if __name__=='__main__':
    try:
        args=parse()
        output=main(args)
        print(json.dumps(output,ensure_ascii=False,indent=2))
        if args.op=='supervise' and control46._result(output)!='recorded':sys.exit(2)
        if args.op=='sequence' and output['status']!='completed':sys.exit(2)
        if args.op=='repository-audit' and not output['covered']:sys.exit(2)
        if args.op=='deliver' and not output.get('readiness'):sys.exit(2)
    except (OSError,ValueError,KeyError,TypeError,zipfile.BadZipFile) as error:
        print(json.dumps(dict(blocked=str(error),next='status → 修复原因后续作'),ensure_ascii=False),file=sys.stderr)
        sys.exit(2)
