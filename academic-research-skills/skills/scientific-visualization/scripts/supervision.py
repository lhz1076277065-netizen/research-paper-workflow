"""Inspect live evidence without mutating a running job. Keep the four verdicts separate."""
import json, time, hashlib, re, os
from pathlib import Path
import phase_control as P
import independent as I
import panel
import review46 as R
import source_audit as A

def read_trace(path):
    events=[]
    with Path(path).open(errors='replace') as f:
        for line in f:
            try:events.append(json.loads(line))
            except ValueError:continue
    return events

def trace_status(root,role,expected=None):
    dest=root/('.receipts-'+role)
    done=dest/'completed.json'
    has_receipt=done.exists()
    if has_receipt:
        r=P.load(done)
        path=Path(r['log'])
        I.require(path.resolve().is_relative_to(dest.resolve()),'不是本席事件文件')
        I.require(I.sha(path)==r['log_sha'] and I.sha(r['report'])==r['digest'],'会话回执有变更')
    else:
        files=list(dest.glob('*/events.jsonl'))
        if not files:return dict(state='not_started')
        path=max(files,key=lambda f:f.stat().st_mtime_ns)
    events=read_trace(path)
    threads={e.get('thread_id') for e in events if e.get('type')=='thread.started'}
    completed=[e['item'] for e in events if e.get('type')=='item.completed' and isinstance(e.get('item'),dict)]
    all_commands=[(n,e['item']) for n,e in enumerate(events,1) if e.get('type')=='item.completed'
                  and isinstance(e.get('item'),dict) and e['item'].get('type')=='command_execution']
    cmds=[c for _,c in all_commands if c.get('exit_code')==0]
    state='started_unconfirmed'
    if has_receipt:
        I.require(threads=={r['thread']} and events and events[-1]['type']=='turn.completed','没有真实完成事件')
        messages=[x.get('text','').strip() for x in completed if x.get('type')=='agent_message']
        I.require(messages and messages[-1]==Path(r['report']).read_text().strip(),'最后答复与会话不符')
        state='completed'
    elif events and events[-1]['type']=='turn.failed':state='failed'
    elif events and events[-1]['type']=='turn.completed':state='awaiting_receipt'
    elif events and events[-1].get('type')=='error' and 'reconnect' in str(events[-1].get('message')).lower():state='reconnecting'
    evidence=R.read_evidence(root,role,r if has_receipt else None,all_commands)
    guide=[x['id'] for x in evidence['guide']]
    manuscript=[x['id'] for x in evidence['paper']]
    if expected:
        I.require(state=='completed' and threads=={expected['thread']},'会话未完成')
    return dict(state=state,threads=sorted(threads),commands=len(cmds),guide_commands=guide,
                input_commands=manuscript,read_evidence=evidence,
                recalculation_evidence=evidence['recalculation'],
                nonzero_commands=[dict(id=c.get('id'),exit_code=c.get('exit_code'),log_line=n)
                                  for n,c in all_commands if c.get('exit_code')!=0],
                web_events=sum(e.get('type')=='web_search' for e in completed),
                last_event=events[-1].get('type') if events else None,inspection_required=state=='completed' and (not guide or not manuscript))

def paired_text(src):
    doc=src/'paper.docx'
    txt=src/'paper.txt'
    if not (doc.exists() and txt.exists()):return 'not_paired'
    def canonical(p):return ''.join(A.extract(p).replace('\u00ad','').split())
    return 'same' if canonical(doc)==canonical(txt) else 'different'

def audit_panel(root,src=None,final=None):
    root=Path(root).resolve()
    src=Path(src).resolve() if src else root/'editor/input'
    sealed=root/'frozen.json'
    seats={};problems=[]
    if sealed.exists():
        f=P.load(sealed)
        roles=list(panel.SEATS) if f.get('first_round') else list(f['seats'])
        try:panel.sealed(root,src,None if f['first_round'] else roles)
        except (ValueError,KeyError,OSError) as exc:problems.append(str(exc))
    else:
        assignment=root/'assignments.json'
        roles=[role for role in panel.SEATS if role in P.load(assignment)] if assignment.is_file() else list(panel.SEATS)
        f={}
        problems.append('未冻结，不可宣布盲审完成')
    for role in roles:
        try:
            seats[role]=trace_status(root,role,f.get('seats',{}).get(role))
            if seats[role]['state']=='failed':problems.append(role+'：会话失败，检查失败事件')
            if seats[role].get('inspection_required'):problems.append(role+'：需人工或主控复核实际读源命令')
        except (ValueError,KeyError,OSError) as e:
            problems.append(role+': '+str(e))
    lineage=root/'review-lineage.json'
    if sealed.exists() and not f.get('first_round'):
        if not f.get('assignments_sha256'):problems.append('历史复审缺少任务摘要，需另核问题清单')
        if not lineage.exists():problems.append('未绑定前轮，无法继承审稿结论')
        if lineage.exists():
            try:
                panel.review_chain(root)
            except (ValueError,OSError,KeyError) as exc:problems.append(str(exc))
    ids=[x for r in seats.values() for x in r.get('threads',[])]
    if len(set(ids))!=len(ids):problems.append('重复会话')
    pair=paired_text(src)
    if pair=='different':problems.append('文本与 Word 不同，需核对差异范围')
    frozen=P.load(root/'snapshot.json') if (root/'snapshot.json').exists() else {}
    if final and I.sha(final)!=frozen.get('paper'+Path(final).suffix.lower()):
        problems.append('终稿与受审稿不同，请关联修订差异及针对性复审')
    conditions=[]
    if f:
        try:
            conditions=[x for x in R.tasks(f['seats']) if x['mandatory']]
        except (ValueError,OSError,KeyError) as err:
            problems.append('无法解析意见 '+str(err))
    return dict(conditions=conditions,unassigned=sorted(set(panel.SEATS)-set(roles)),
                round_clear=bool(f and all(v['verdict']=='PASS' for v in f['seats'].values())),
                expected_seats=len(roles),snapshot=frozen.get('paper.docx'),text_match=pair,first_round=f.get('first_round'),
                roles=seats,completed=sum(x['state']=='completed' for x in seats.values()),
                unique_threads=len(set(ids)),problems=problems,verdicts={k:v['verdict'] for k,v in f.get('seats',{}).items()},
                publication_authorized=False)

def inspect_steps(workdir):
    import workflow as W
    project=W.locate(Path(workdir).resolve())
    I.require(project,'无专业项目记录')
    path=project/W.META
    phase=P.load(W.G.resolve(project,P.load(path/'project.json')['phase']))
    statuses=W.assess(phase)
    rows=[]
    for t in phase['v4']['tasks']:
        k=t['id']
        x=dict(role=k,status=statuses[k])
        if t.get('dir'):
            d=Path(t['dir'])
            try:
                b=P.load(d/'begin.json')
                x.update(id=b['id'],repository=b['source']['repository'],version=b['source']['commit'],
                         entry=b['source']['entry'],step_folder=str(d),started=b['started_ns'])
                if b['v4'].get('native_first'):
                    import native_dispatch as N
                    upstream=N.verify(b['v4']['native_first'],b['capability'],[a['path'] for a in b['inputs']],b['id'],b['v4']['cache'])
                    x.update(upstream_calls=upstream['calls'],upstream_status=upstream['status'])
                ledger=b['v4'].get('publication',{}).get('ledger')
                if ledger and Path(ledger).is_file():
                    citations=P.load(ledger)['rows']
                    x['repeated_support']=W.Publication.repeated_support(citations)
                    x['excerpt_conflicts']=W.Publication.excerpt_conflicts(citations)
                    x['citation_review_required']=bool(x['repeated_support'] or x['excerpt_conflicts'])
                if (d/'run.json').exists():
                    r=P.load(d/'run.json')
                    for ref in r['files']+r['outputs']:W.F.verify(ref)
                    x.update(programs=[f['path'] for f in r['files']],outputs=r['outputs'],native=len(r.get('native',[])),
                             execution_verified=r['step']==b['id'] and r['check']=={'passed':True,'outputs':[f['sha256'] for f in r['outputs']]})
                if (d/'finish.json').exists():
                    f=P.load(d/'finish.json')
                    W.F.check(W.INDEX,b,f)
                    if f.get('native_receipt'):
                        x['upstream_summary']=f['native_receipt']
                        x['upstream_calls']+=P.load(f['native_receipt']['output']['path'])['calls']
                    acts=P.load(f['work_report']['path'])['actions']
                    x.update(mode=f['use']['mode'],anchored_actions=len(acts),unique_excerpts=len(set(a['source_excerpt'] for a in acts)),
                             outputs=f['outputs'],file_contract='verified',semantic_certification=False)
            except (ValueError,OSError,KeyError) as e:x.update(error=str(e))
        rows.append(x)
    return dict(project=str(project),steps=rows,phase=phase['status'],recorded_at=time.time())

def monitor(args):
    result={}
    if args.phase_root:result['professional']=inspect_steps(args.phase_root)
    if args.panel_root:result['review']=audit_panel(args.panel_root,args.snapshot,args.paper)
    I.require(result,'提供 --phase-root 或 --panel-root，另可用 --snapshot 与 --paper 指明受审版及当前稿。')
    return result

def bundle(project,target,extras=()):
    """Preserve exact bytes of old receipts, including private temporary inputs.
    This is an archive, never a replacement execution receipt."""
    import tempfile, shutil
    import workflow as W
    src=W.locate(Path(project).resolve())
    I.require(src,'找不到执行项目')
    target=Path(target).resolve()
    I.require(not target.exists() and not target.is_relative_to(src/W.META),'以新目录归档，不能覆盖已有回执')
    target.parent.mkdir(parents=True,exist_ok=True)
    meta=src/W.META
    phase=W.G.resolve(src,P.load(meta/'project.json')['phase'])
    with W.inspect_lock(phase):
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            out=Path(tmp)/'archive'
            out.mkdir(mode=0o700)
            state=P.load(phase)
            I.require(not state.get('owned_processes'),'运行中不能建立最终归档')
            report=inspect_steps(src)
            seen={}
            def keep(p):
                p=Path(p).resolve()
                if str(p) in seen:return
                I.require(p.is_file(),'附件不存在 '+str(p))
                digest=I.sha(p)
                dest=out/'objects'/digest
                if not dest.exists():
                    dest.parent.mkdir(exist_ok=True)
                    shutil.copyfile(p,dest)
                    I.require(digest==I.sha(dest),'复制时输入发生变化')
                seen[str(p)]=digest
            keep(phase)
            for p in meta.rglob('*'):
                if p.is_file() and not p.is_symlink() and not p.name.endswith('.lock'):keep(p)
            def walk(v):
                if isinstance(v,list):
                    for x in v:walk(x)
                if isinstance(v,dict):
                    if isinstance(v.get('path'),str) and v.get('sha256') and Path(v['path']).is_absolute():
                        p=Path(v['path'])
                        if p.is_file():keep(p)
                    for x in v.values():walk(x)
            for p in meta.glob('*/*.json'):
                if p.name in ('begin.json','finish.json','work.json','run.json','references.json','software.json'):walk(P.load(p))
            for p in extras:keep(p)
            P.save(out/'index.json',dict(project=str(src),created=time.time(),original_paths=seen,steps=report['steps'],
                                        scope='snapshot_only',later_attachments=list(map(str,extras))))
            os.rename(out,target)
    return audit_bundle(target)

def audit_bundle(target):
    target=Path(target).resolve()
    index=P.load(target/'index.json')
    for value in set(index['original_paths'].values()):
        I.require(re.fullmatch('[0-9a-f]{64}',value) and I.sha(target/'objects'/value)==value,'归档缺件或被修改')
    return dict(archive=str(target),files=len(index['original_paths']),index_sha256=I.sha(target/'index.json'),
                status='bytes_verified_only')

def probe(a):
    """Opt-in negative controls for trusted local, self-contained Python checkers."""
    import csv, subprocess, tempfile, sys, shutil
    import professional_flow as flow
    I.require(a.verify and a.output and a.mutate,'指定可信 --verify、--output 和 --mutate 表序号,数据行号,字段,新值')
    paths=[Path(v).resolve() for v in [a.verify,*(a.input or []),*a.output]]
    originals=[flow.ref(p) for p in paths]
    checks=[]
    def run(case,control=False):
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)
            copies=[]
            for idx,p in enumerate(paths):
                dest=work/str(idx)/p.name
                dest.parent.mkdir()
                shutil.copyfile(p,dest)
                copies.append(dest)
            inputs=copies[1:-len(a.output)]
            outputs=copies[-len(a.output):]
            if case:
                fields=case.split(',',3)
                I.require(len(fields)==4,'需要表序号,数据行号,字段,新值')
                table,row=map(int,fields[:2])
                I.require(1<=table<=len(outputs) and row>=1,'从 1 开始编号')
                f=outputs[table-1]
                with f.open(encoding='utf-8-sig',newline='') as stream:data=list(csv.reader(stream))
                I.require(row<len(data) and data[0].count(fields[2])==1,'缺行或字段不唯一')
                col=data[0].index(fields[2])
                I.require(col<len(data[row]) and data[row][col]!=fields[3],'没有实际变更')
                if not control:data[row][col]=fields[3]
                with f.open('w',encoding='utf8',newline='') as stream:csv.writer(stream).writerows(data)
            digests=[I.sha(p) for p in outputs]
            try:
                proc=subprocess.run([sys.executable,'-I',copies[0],*inputs,'--outputs',*outputs],cwd=work,
                                    capture_output=True,timeout=60)
            except subprocess.TimeoutExpired:return 'inconclusive'
            if digests!=[I.sha(p) for p in outputs]:return 'inconclusive'
            if proc.returncode:
                return 'rejected' if b'AssertionError' in proc.stderr.splitlines()[-1:] or proc.stderr.rstrip().split(b'\n')[-1].startswith(b'AssertionError:') else 'inconclusive'
            try:report=json.loads(proc.stdout)
            except (ValueError,UnicodeError):return 'inconclusive'
            if not isinstance(report,dict):return 'inconclusive'
            if report.get('passed') is False:return 'rejected'
            return 'accepted' if report.get('passed') is True and report.get('outputs')==digests else 'inconclusive'
    I.require(run(None)=='accepted','原始样本未通过，不能推断负例拦截效果')
    for case in a.mutate:
        I.require(run(case,True)=='accepted','仅改变 CSV 序列化即失败，不能认定拦截成功')
        checks.append(dict(case=case,result=run(case)))
    for ref in originals:flow.verify(ref)
    return dict(baseline='accepted',cases=checks,files=originals,passed=all(c['result']=='rejected' for c in checks))
