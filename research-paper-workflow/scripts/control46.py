"""Read-only progress accounting and durable, fail-closed local job receipts."""
import hashlib,json,os,re,sys,subprocess,time,uuid
from pathlib import Path
import phase_control as P
import professional_flow as F

def state_summary(state):
    current={};missing=[];cancelled=set();warnings=[]
    for z in state.get('professional_pending',[]):
        if z.get('status')=='cancelled' and z.get('step_id'):cancelled.add(z['step_id'])
    tasks=state.get('v4',{}).get('tasks',[])
    for t in tasks:
        k=t['id'];folder=t.get('dir')
        if not folder:missing.append(k);continue
        try:
            d=Path(folder);a=P.load(d/'begin.json');b=P.load(d/'finish.json')
            if not (a['capability']==k and b['capability']==k and a['id']==b['step_id']==d.name and
                    b['status']=='completed_for_handoff' and a['id'] not in cancelled):
                raise ValueError('交接身份或状态不符')
            current[k]=dict(id=a['id'],receipt=F.ref(d/'finish.json'))
        except (OSError,KeyError,ValueError,TypeError) as e:
            missing.append(k);warnings.append(dict(role=k,reason=str(e)))
    active={Path(t['dir']).name for t in tasks if t.get('dir')}
    return dict(id=state['id'],scope=state.get('scope'),phase=state['status'],tasks=len(tasks),current=current,
                history_cancelled=len(cancelled-active),cancelled_current=sorted(cancelled&active),missing=missing,
                handoff_files_complete=bool(tasks) and not missing,verified=False,diagnostics=warnings)

def resume_info(parent,requested):
    import workflow as W
    meta=P.load(parent/W.META/'project.json');path=W.G.resolve(parent,meta['phase'])
    state=P.load(path);W.require(meta['id']==state['id'],'父项目身份不符')
    have={t['id'] for t in state['v4']['tasks']}
    extra=list(dict.fromkeys(k for k in (requested or []) if k not in have))
    command=['--root',str(parent)]
    allow=state['status']=='active' and P.guard(state)['allowed']
    return dict(existing_project=str(parent),project_id=meta['id'],phase=str(path),created=False,
                next=['add',*command,'--steps',*extra] if extra and allow else ['status',*command],
                missing_steps=extra,changes_allowed=allow,
                independent=['init','--goal','<独立核查目标>','--parent-project',str(parent),'--root','<独立同级新目录>','--steps',*(requested or [])])

def tasks(events):
    """A plan is not proof of execution. Supersession requires an explicit owner and verified output."""
    if not isinstance(events,list):raise ValueError('派生记录必须按时序列出')
    by_id={};open_ids=[];issues=[]
    for event in events:
        key=event['id'];old=by_id.get(key);status=event['status']
        if status not in {'assigned','interrupted','failed','running','completed','taken_over'}:
            raise ValueError('未知派生状态')
        if not event.get('owner') or (old and old['owner']!=event['owner'] and status!='taken_over'):
            raise ValueError('缺任务负责人或接管记录')
        if not key or (old is None)!=(status=='assigned'):raise ValueError('分派必须恰好一次且在首位')
        if old and old['status']=='completed':raise ValueError('已交卷不可覆盖')
        if old and old['status'] in ('failed','interrupted') and not (
                status=='taken_over' or status=='running' and event.get('reason')):
            raise ValueError('中断后须记录续办或接管')
        if status=='taken_over':
            if old and event['owner']==old['owner']:raise ValueError('同一负责人请使用续办')
            if not old or event.get('from')!=old['owner'] or not event.get('reason'):raise ValueError('接管来源或原因缺失')
        if status=='completed':
            if not old or not event.get('artifacts') or not event.get('receipt'):raise ValueError('派生结果缺少分派、回执或产物')
            F.verify(event['receipt']);r=P.load(event['receipt']['path'])
            if any(r.get(k)!=event.get(k) for k in ('id','owner','artifacts')) or r.get('status')!='completed':
                raise ValueError('派生结果身份不符')
            for f in event['artifacts']:F.verify(f)
        by_id[key]=event
    for k,v in by_id.items():
        if v['status']!='completed':
            open_ids.append(k)
            issues.append(dict(id=k,owner=v['owner'],status=v['status'],next='核实原进程和回执，再接管未完成部分'))
    return dict(tasks=by_id,open=open_ids,actions=issues,complete=not open_ids)

def _result(o):
    """Propagate every non-success, including deep structured children and role maps."""
    if not isinstance(o,dict) or not o:return 'unknown'
    if o.get('error') or o.get('inspection_required') or o.get('missing') or o.get('citation_review_required'):return 'needs_review'
    if o.get('unresolved') or o.get('last_error') or o.get('phase')=='paused':return 'blocked'
    if any(isinstance(x,dict) and x.get('mandatory') for x in (o.get('conditions') or [])):return 'blocked'
    if str(o.get('status','')).startswith('stale'):return 'blocked'
    if o.get('blocked') or o.get('problems') or o.get('errors') or o.get('stop_reasons') or o.get('repairs'):
        return 'blocked'
    if (o.get('guard') or {}).get('allowed') is False or o.get('phase_status')=='paused':return 'blocked'
    finding=o.get('kind')=='quality_findings' and o.get('exit') in (0,1)
    if (o.get('exit') not in (None,0) and not finding) or any(
            o.get(k) not in (None,0) for k in ('exit_code','returncode','signal')):return 'failed'
    if o.get('status') in ('failed','blocked','error','needs_revision','needs_evidence','ineligible','paused','interrupted','timeout','unknown','not_started','stale'):
        return 'failed'
    if o.get('verdict') in ('revise','REVISE','BLOCKED','unverified','ineligible') or any(
            o.get(k) is False for k in ('clear','passed','readiness','allowed','ok','success','round_clear','execution_verified','review_ready')):return 'needs_review'
    states=[]
    for key in ('results','calls','children','child','steps','result','publication','summary','audit','review','professional','story','outcome','check'):
        v=o.get(key)
        if key in ('steps','story','publication','children','results','calls') and isinstance(v,dict):
            states.append(_result(v) if v else 'recorded')
            for item in v.values():
                if isinstance(item,str) and (item in ('needs_revision','blocked','failed','paused') or item.startswith('stale')):return 'blocked'
            v=[item for item in v.values() if isinstance(item,dict) and item]
        if isinstance(v,dict):v=[v]
        if isinstance(v,list):
            states.extend(_result(x) for x in v if isinstance(x,dict))
    if any(x not in ('recorded','findings') for x in states):return 'child_failed'
    if finding or 'findings' in states or o.get('findings') or o.get('status')=='findings':return 'findings'
    return 'recorded'

def command_result(op,obj):
    """Validate the local CLI envelope before using optional data in a batch."""
    fields={'check':('verified','phase_status'),'begin':('step','report','next'),
            'lookup':('publication',),'finish':('finished','next'),'run':('outputs','attempt'),
            'status':('steps','guard','status'),'native-run':('policy','receipt','calls','status'),
            'native-check':('policy','receipt','calls','status'),'deliver':('version','readiness','review')}
    info=dict(schema='4.6',operation=op,missing=[],optional={},status='unknown')
    if not isinstance(obj,dict) or not obj:return info
    for key in ('discovery','findings'):
        info['optional'][key]='absent' if key not in obj else 'null' if obj[key] is None else 'present'
    if op=='supervise':
        if not any(isinstance(obj.get(k),dict) and obj[k] for k in ('professional','review')):
            info['missing'].append('professional|review')
    elif op in fields:
        info['missing']=[k for k in fields[op] if k not in obj or obj[k] is None]
    else:return info
    try:state=_result(obj)
    except (TypeError,ValueError,AttributeError):return info
    if state!='recorded':
        info['status']=state
        return info
    if info['missing'] or obj.get('schema') not in (None,'4.6'):return info
    if op=='check' and not (isinstance(obj['verified'],list) and obj['verified']):return info
    if op=='lookup' and not obj['publication']:return info
    if op in ('native-run','native-check') and not (isinstance(obj['calls'],list) and obj['calls'] and
            obj['status']=='executed' and all(isinstance(c,dict) and c.get('status')=='executed' for c in obj['calls'])):return info
    if op=='deliver' and (obj['readiness'] is not True or obj['version'] not in ('4.6','4.6.0','4.6.1','4.6.2','4.7.0','4.8.0','4.9.0','4.9.1','4.9.2')):return info
    if op=='supervise':
        if 'review' in obj and (not isinstance(obj['review'],dict) or obj['review'].get('round_clear') is not True):return info
        if 'professional' in obj and (not isinstance(obj['professional'],dict) or not obj['professional'].get('steps')):return info
    if op=='status' and not isinstance(obj['steps'],dict):return info
    info['status']=state
    return info

def run_sequence(plan,dest,workflow):
    """Execute workflow subcommands separately. No shell, no implicit replay of writes."""
    p=Path(plan).resolve();spec=P.load(p);root=Path(spec['root']).resolve(strict=True)
    d=Path(dest).resolve();d.mkdir(mode=0o700,parents=True,exist_ok=False)
    jobs=spec.get('jobs')
    if not isinstance(jobs,list) or not jobs:raise ValueError('空批次')
    result=dict(plan=F.ref(p),root=str(root),attempts=[],status='running',publication_authorized=False)
    path=d/'sequence.json';P.save(path,result)
    for num,job in enumerate(jobs):
        args=job['args']
        if not isinstance(args,list) or not args or not all(isinstance(a,str) for a in args) or args[0] not in {
                'lookup','check','begin','finish','run','status','native-run','native-check','supervise','deliver'}:
            raise ValueError('批次只允许列出的本地工作流子命令')
        if any(a.startswith('--ro') for a in args):raise ValueError('批次统一绑定根目录')
        cmd=[sys.executable,'-B',str(workflow),*args,'--root',str(root)]
        for retry in range(2):
            record=dict(index=num,command=cmd,started_ns=time.time_ns(),attempt=retry+1,status='running')
            result['attempts'].append(record);P.save(path,result)
            try:
                # The caller watches this process. Do not detach or retry on an observation timeout.
                cp=subprocess.run(cmd,cwd=root,stdin=subprocess.DEVNULL,capture_output=True)
                raw=cp.stdout+cp.stderr;log=d/f'{num}-{retry}.log';log.write_bytes(raw)
                try:
                    obj=json.loads(cp.stdout or cp.stderr)
                    record['result']=command_result(args[0],obj)
                    state=record['result']['status']
                except (ValueError,UnicodeError):state='unknown'
                if cp.returncode and state not in ('blocked','failed'):state='failed'
                record.update(exit=cp.returncode,signal=-cp.returncode if cp.returncode<0 else None,
                              status=state,log=F.ref(log),ended_ns=time.time_ns())
                network=bool(re.search(rb'HTTP (?:429|502|503|504)|timed out|Temporary failure',raw,re.I))
                if retry==0 and network and cp.returncode>0 and args[0] in ('native-check','status','check'):
                    record['recovery']='retry_read_only';P.save(path,result);time.sleep(.2);continue
                break
            except OSError as e:
                record.update(status='failed',error=str(e));break
        if record['status']!='recorded':
            result.update(status='blocked',blocked=num+1,next='检查当前子命令回执，解决后只续未完成步骤')
            break
    else:result.update(status='completed')
    P.save(path,result)
    return dict(**result,receipt=F.ref(path))
