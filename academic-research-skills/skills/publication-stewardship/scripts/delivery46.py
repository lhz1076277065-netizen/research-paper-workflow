"""Assemble a reproducible read-only dossier. No publication operations."""
import hashlib,json,difflib,collections,os
from pathlib import Path
import phase_control as P
import professional_flow as F
import capabilities as C
import publication_check as Pub
import citation46 as Q
import control46 as Ctrl
import source_audit as A
import panel,review46

ERRORS=(ValueError,OSError,KeyError,TypeError,IndexError,AttributeError,ImportError)

def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def bind(p,expected=None):
    p=Path(p)
    if not p.is_file() or p.is_symlink():raise ValueError('非独立文件 '+str(p))
    f=F.ref(p)
    if expected and f['sha256']!=expected:raise ValueError('文件已改变 '+str(p))
    return f

def revisions(roots,paper,project,files):
    chain=[]
    for folder in roots:
        p=Path(folder);s=P.load(p/'snapshot.json')
        if s!=panel.manifest(p/'editor/input'):raise ValueError('实际材料与快照不符')
        chain.append(dict(id=digest([project,s]),parent=chain[-1]['id'] if chain else None,
                          snapshot=bind(p/'snapshot.json'),frozen=bind(p/'frozen.json'),files=s))
    new=bind(paper)
    before=chain[-1]['files'] if chain else {}
    prior=chain[-1]['id'] if chain else None
    changes=[];invalidates=set()
    if roots and before.get('paper.docx')!=new['sha256']:
        last=Path(roots[-1])/'editor/input/paper.docx'
        a,b=[A.extract(x).splitlines() for x in (last,paper)]
        for op,i,j,k,l in difflib.SequenceMatcher(None,a,b,autojunk=False).get_opcodes():
            if op!='equal':
                changes.append(dict(kind=op,old=[i+1,j],new=[k+1,l],old_hash=digest(a[i:j]),new_hash=digest(b[k:l])))
        invalidates.update(panel.SEATS)
    attachments={}
    for item in files:
        key=item['role']+'/'+item.get('name',Path(item['path']).name)
        if key in attachments:raise ValueError('同名同用途的附件需明确区分')
        f=bind(item['path'],item.get('sha256'));attachments[key]=f
        if item.get('snapshot_key') and before.get(item['snapshot_key'])!=f['sha256']:
            invalidates.update(panel.SEATS)
    return dict(id=digest([project,prior,new['sha256'],{k:x['sha256'] for k,x in attachments.items()}]),
                parent=prior,history=chain,word=new,attachments=attachments,changed_paragraphs=changes,
                invalidates=sorted(invalidates))

def audit_ledger(file,paper,allowed):
    p=Path(file);book=P.load(p);start=P.load(p.with_name('begin.json'));fin=P.load(p.with_name('finish.json'))
    if start['phase']['id'] not in allowed:raise ValueError('台账不属于本项目或已关联的核验项目')
    if start['id']!=fin['step_id'] or start['capability']!='citation-audit' or start['purpose']!='formal':
        raise ValueError('无正式核引交接')
    record=fin['publication']
    if record['ledger']!=bind(p) or record['paper']!=book['paper'] or book['paper']['sha256']!=paper['sha256']:
        raise ValueError('引用回执与稿件不符')
    F.verify(fin['work_report'])
    if start['v4']['publication'].get('verification')=='4.6':
        current_receipt(p.with_name('finish.json'),start,allowed)
    checked=Pub.check_ledger(start,P.load(fin['work_report']['path']))
    if checked!=record:raise ValueError('核引结果已改变')
    if not record['clear']:raise ValueError('引文或附录仍有缺证')
    # Keep previous releases as evidence, never silently issue a new semantic clearance.
    legacy=record.get('verification')!='4.6'
    if not legacy:F.check(C.load(C.index_path()),start,fin)
    ids=[];hits=0;proofs=0;signals=[];doc=Q.norm(A.extract(paper['path']))
    for row in book['rows']:
        for c in row['claims']:
            if Q.norm(c['text']) not in doc:raise ValueError('交付稿未命中论断')
            hits+=1;proofs+=len(c['evidence'])
            flags=Q.warnings(c)
            if flags:signals.append(dict(id=row['id'],line=c['line'],flags=flags))
        ids.append([row['id'],row['metadata'],row['identity'],
                    [(c['line'],c['text'],c['status']) for c in row['claims']]])
    return dict(ledger=bind(p),receipt=bind(p.with_name('finish.json')),identity=digest(ids),legacy=legacy,
                count=len(ids),claims=hits,passages=proofs,signals=signals,verified46=not legacy and not signals)

def select(ledgers,paper,allowed):
    matches=[];excluded=[];disputed=[]
    for file in dict.fromkeys(map(str,ledgers)):
        try:
            book=P.load(file)
            if book['paper']['sha256']!=paper['sha256']:excluded.append(dict(path=file,reason='稿件版本不同'));continue
            matches.append(audit_ledger(file,paper,allowed))
        except ERRORS as e:
            entry=dict(path=file,reason=str(e))
            excluded.append(entry)
            # An unresolved signed result for the same submission is never hidden by a later pass.
            try:
                f=P.load(Path(file).with_name('finish.json'));a=P.load(Path(file).with_name('begin.json'))
                if a['phase']['id'] in allowed and a['capability']=='citation-audit' and a['purpose']=='formal' and f['publication']['paper']['sha256']==paper['sha256']:
                    disputed.append(entry)
            except ERRORS:pass
    conflict=bool(disputed) or len(set(m['identity'] for m in matches))>1
    pick=None if conflict or not matches else max(matches,key=lambda m:(not m['legacy'],Path(m['ledger']['path']).stat().st_mtime_ns))
    return dict(matches=matches,selected=pick,excluded=excluded,conflict=conflict,disputed=disputed,
                clear=bool(pick and pick['verified46'] and all(m['verified46'] or m['legacy'] for m in matches)))

def phases(paths):
    states=[];issues=[];seen=set()
    for path in paths:
        try:
            s=P.load(path)
            if s['id'] in seen:raise ValueError('阶段 ID 重复')
            seen.add(s['id'])
            z=Ctrl.state_summary(s);z['file']=bind(path)
            states.append(z)
        except ERRORS as e:issues.append(dict(file=str(path),reason=str(e)))
    return states,issues

def current_receipt(p,a,allowed):
    phase=Path(a['phase']['path']).resolve();state=P.load(phase)
    if state['id']!=a['phase']['id'] or state['id'] not in allowed or state['status'] not in ('active','completed'):
        raise ValueError('交接所属阶段身份或活动状态不符')
    if isinstance(allowed,dict) and phase!=Path(allowed[state['id']]).resolve():raise ValueError('阶段文件不在清单')
    selected=[t for t in state['v4']['tasks'] if t['id']==a['capability']]
    if len(selected)!=1 or not selected[0].get('dir') or (Path(selected[0]['dir'])/'finish.json').resolve()!=p.resolve():
        raise ValueError('交接不属于当前任务')
    F.require_current(state,a)
    if any(z.get('step_id')==a['id'] and z.get('status')=='cancelled' for z in state.get('professional_pending',[])):
        raise ValueError('引用已取消的任务')

def verify_formal_receipt(file,role,project):
    p=Path(file);a=P.load(p.with_name('begin.json'));b=P.load(p)
    if a['phase']['id'] not in project or a['capability']!=role or a['purpose']!='formal':
        raise ValueError('缺少本项目要求的正式步骤 '+role)
    current_receipt(p,a,project)
    F.check(C.load(C.index_path()),a,b)
    return b

def build(spec):
    project=spec['project_id'];paper=Path(spec['paper']).resolve();roots=list(map(Path,spec['panels']))
    if not project or not roots or paper.suffix.lower()!='.docx':raise ValueError('缺项目、审稿链或交付 Word')
    states,errors=phases(spec['phases'])
    allowed={s['id']:s['file']['path'] for s in states}
    if project not in allowed:raise ValueError('项目 ID 与阶段不符')
    problems=[];revisions_out=revisions(roots,paper,project,spec.get('files',[]))
    if errors:problems.append('阶段证据缺失')
    if not next(s for s in states if s['id']==project)['handoff_files_complete']:problems.append('主阶段尚有任务缺交接')
    main_state=P.load(allowed[project])
    if spec.get('consistency') or (main_state.get('workflow_version')=='4.7.0' and main_state['scope']=='full'):
        import research47
        try:
            frozen=roots[-1]/'editor/input'
            require_spec=P.load(spec['consistency'])
            revisions_out['consistency']=research47.compare(frozen,require_spec)
        except ERRORS as e:problems.append('补齐同版主张与材料对照 '+str(e))
    if main_state['status'] not in ('active','completed') or (main_state['scope']=='full' and main_state['stage']!='delivery'):
        problems.append('主阶段暂停或未通过交付出口')
    for f in spec.get('files',[]):
        if not f.get('snapshot_key') or not f.get('sha256'):problems.append('附件未绑定冻结材料');break
    review=review46.summarize(roots,paper)
    if not review['review_ready'] or revisions_out['invalidates']:problems.append('需按未决条件与稿件变动复核')
    refs=select(spec.get('ledgers',[]),revisions_out['word'],allowed)
    if not refs['clear']:problems.append('补核同版引文语义与撤更情况')
    jobs=Ctrl.tasks(spec.get('events',[]))
    jobs['declared']='events' in spec
    if not jobs['declared']:
        jobs['complete']=False
        problems.append('缺派生任务记录，未分派也须明确登记')
    elif not jobs['complete']:problems.append('处理未交卷的派生任务')
    proof={}
    for role in ('robustness-reproducibility','manuscript-writing','submission-packaging'):
        try:
            receipt=spec.get('receipts',{})[role]
            b=verify_formal_receipt(receipt,role,allowed)
            a=P.load(Path(receipt).with_name('begin.json'))
            phase=P.load(a['phase']['path'])
            if phase['id']!=project:
                parent=phase.get('parent_project') or {}
                if parent.get('id')!=project:raise ValueError('跨阶段缺父项目连接')
                F.verify(parent['project'])
                if P.load(parent['project']['path'])['id']!=project:raise ValueError('关联项目指针已改变')
            if role=='submission-packaging':
                work=P.load(b['work_report']['path'])
                if Path(work['panel_root']).resolve()!=roots[-1].resolve():raise ValueError('打包与审稿链不同')
                if not any(bind(work['citation_receipt'])==m['receipt'] for m in refs['matches'] if m['verified46']):
                    raise ValueError('打包与核引回执不同')
                if not b['publication'].get('form_verified'):raise ValueError('表单未核')
                if P.load(Path(receipt).with_name('begin.json'))['v4']['publication']['paper']['sha256']!=revisions_out['word']['sha256']:
                    raise ValueError('打包稿已变')
            elif not b.get('science',{}).get('evaluated'):raise ValueError('缺 4.6 反证记录')
            elif role=='manuscript-writing' and not any(x['sha256']==revisions_out['word']['sha256'] for x in b['outputs']):
                raise ValueError('写作交接稿与当前版本不一致')
            if role=='manuscript-writing':
                prior=proof.get('robustness-reproducibility',{}).get('science') or {}
                if not prior.get('result') or b['science'].get('result')!=prior['result']:
                    raise ValueError('稿件与实证复算记录不一致')
            proof[role]=dict(file=bind(receipt),science=b.get('science'),publication=b.get('publication'))
        except ERRORS as e:
            proof[role]=dict(missing=str(e));problems.append('补齐 '+role)
    if not problems:
        import workflow as W
        steps=W.assess(main_state)
        if not steps or any(z!='verified' for z in steps.values()):problems.append('当前阶段交接已失效')
        if main_state['scope']=='full':W.D.stage_exit(main_state,'completed')
    last=review['latest'];summary=[f"末轮 {last['passed']}/{last['assigned']}，同稿六席全过 {review['six_current_pass']}",
        '同版引文台账 '+('已定位' if refs['selected'] else '待判定'),
        '稿件与末轮'+('一致' if review['current_paper_match'] else '有差异'),
        '只供内部验收，外部操作另需明确授权']
    return dict(version='4.7.0',project_id=project,revision=revisions_out,phases=states,phase_errors=errors,
                jobs=jobs,review=review,citations=refs,evidence=proof,summary=summary,
                next=problems,readiness=not problems,publication_authorized=False,scientific_validity_certified=False)

def automatic(root,s,src,current):
    """Automatic research may reach internal_candidate only, never a submission."""
    paper=Path(src)/'paper.docx';target=P.load(Path(src)/'venue.json');problems=[]
    data=dict(readiness=False,scope='internal_candidate_only',publication_authorized=False,next=problems)
    try:
        t=(Path(root)/('terminal'+str(s['round']))).resolve()
        decision=P.load(t/'verdict.json');venue=(t/decision['venue_receipt']).resolve()
        receipt=Path(s['delivery']['citation_receipt']).resolve()
        if not venue.is_relative_to(t) or not receipt.is_relative_to(t):raise ValueError('审计凭据必须来自本轮终检')
        history=list(reversed(panel.review_chain(current)['rounds']))
        data['revision']=revisions(history,paper,str(Path(root).resolve()),[])
        info=review46.summarize(history,paper);data['review']=info
        if not info['review_ready'] or s.get('unresolved'):problems.append('回到审稿处置表继续核对')
        start=P.load(venue.with_name('begin.json'));v=P.load(venue)
        if start['v4']['publication'].get('verification')!='4.6':raise ValueError('需重查期刊')
        decision_v=verify_formal_receipt(venue,'journal-intelligence',{start['phase']['id']})
        spec=P.load(v['work_report']['path'])['venue']
        if decision['venue_status']!='eligible' or not decision_v['publication']['clear'] or not Q.same_target(target,spec):
            problems.append('重核目标刊及栏目资格')
        data['journal']=bind(venue)
        c=P.load(receipt);ledger=c['publication']['ledger']['path']
        refs=audit_ledger(ledger,bind(paper),{P.load(receipt.with_name('begin.json'))['phase']['id']})
        if refs['receipt']!=bind(receipt) or not refs['verified46']:problems.append('逐条核对原文与主张')
        data['citation']=refs
        if s.get('version')=='4.7.0':
            import research47
            if panel.manifest(src)!=P.load(Path(current)/'snapshot.json'):raise ValueError('附件版本发生变化')
            data['consistency']=research47.compare(src,P.load(t/'consistency.json'))
            if decision.get('material_conflicts')!=[]:
                problems.append('逐项解决终检材料差异，核对 verdict.json 的 material_conflicts')
    except ERRORS as e:problems.append('补终稿核验凭据 '+str(e))
    data['readiness']=not problems
    return data

def cli(a):
    path=Path(a.manifest or Path(a.root)/'.research-v4/delivery.json').resolve()
    spec=P.load(path);result=build(spec)
    result['manifest']=bind(path)
    if a.destination:
        target=Path(a.destination).resolve()
        if target.exists() or target.is_symlink():raise ValueError('请用新的汇总文件，不覆盖旧回执')
        F.save_new(target,result)
    return result
