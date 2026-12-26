"""Persistent local conductor. Only an explicit research request starts a project.
Workers may prepare a candidate. This entry never submits, signs or pays.
"""
import contextlib,datetime,fcntl,json,math,os,shutil,signal,subprocess,sys,time,uuid
from pathlib import Path
import phase_control as P
import independent as I
from independent import require
import frontier, panel, repair

WEIGHTS=(25,20,15,15,15,10)
MAX_BYTES=200_000_000_000
ROOT=Path(__file__).resolve().parents[1]
def inside(folder,rel):
    p=(folder/rel).resolve()
    require(p.is_relative_to(folder.resolve()) and p.is_file() and p.stat().st_size,'无有效成果 '+str(rel))
    return p

def shortlist(folder):
    rows=P.load(folder/'candidates.json')
    require(isinstance(rows,list) and len(rows)>=2,'需比较多个可区分的方向')
    seen=set()
    for r in rows:
        require(all(isinstance(r.get(k),str) and r[k].strip() for k in ('id','question','value','novelty','counterevidence','test','venue','limits')),'缺比较依据')
        require(r['id'] not in seen and r['question'] not in seen,'重复候选题')
        seen.update((r['id'],r['question']))
        require(len(r['scores'])==6 and all(type(x) in (int,float) and 0<=x<=5 for x in r['scores']),'需六维有据评分')
        require(r['sources'] and all(x.startswith('https://') for x in r['sources']),'缺近期可核验的公开来源')
        r['priority']=round(sum(x*w for x,w in zip(r['scores'],WEIGHTS))/5,3)
        if r.get('pilot'):r['pilot_hash']=I.sha(inside(folder,r['pilot']))
    return sorted(rows,key=lambda x:-x['priority'])

def ensurecopy(src,dest):
    require(src.resolve()==dest.resolve() or not dest.resolve().is_relative_to(src.resolve()),'不能把快照复制到自身子目录')
    require(not any(p.is_symlink() for p in src.rglob('*')),'拒绝包含符号链接的材料')
    if not dest.exists():shutil.copytree(src,dest)
    require(panel.manifest(src)==panel.manifest(dest),'输入副本有变动，请保留旧版重新建立任务')

def safe_role_details(roles):
    return json.dumps(frontier.sources(roles),ensure_ascii=False)

def init(root,goal,minutes=None,src=None):
    root=Path(root).resolve()
    require(root not in (Path('/'),Path.home()),'只允许独立项目')
    root.mkdir(parents=True,exist_ok=True)
    statefile=root/'autonomy.json'
    with P.locked(statefile):
        if statefile.exists():
            state=P.load(statefile)
            require(not goal or state['goal']==goal,'另一个任务已占用，不能覆盖')
            return state
        require(not (root/'.research-v4/project.json').exists(),'已有旧项目须先恢复，或指定新的独立验收目录')
        require(minutes is None or (minutes>0 and math.isfinite(minutes)),'预算无效')
        now=time.time()
        state=dict(version='4.5.6',day=datetime.date.today().isoformat(),goal=goal or '从零自主开展一项研究，完成一篇有发表价值的论文',
                   created=now,deadline=now+minutes*60 if minutes else None,branches=[],history=[],
                   stage='review' if src else 'frontier',round=1,status='active',interventions=0,transferred=0,
                   unresolved=[],attempts={},scope='existing_manuscript' if src else 'autonomous_research')
        if src:
            ensurecopy(Path(src),root/'snapshot')
            state['input']=panel.manifest(root/'snapshot')
        P.save(statefile,state)
    return state

def stop(root,state):
    if (root/'PAUSE').is_file():return 'user_pause'
    if state.get('deadline') and time.time()>=state['deadline']:return 'authorized_limit'
    if state.get('transferred',0)>=MAX_BYTES:return 'download_limit'
    return None

def transfer(root,state):
    sizes={p.relative_to(root).as_posix():p.stat().st_size for p in root.rglob('*') if p.is_file() and not p.is_symlink()}
    require(sum(sizes.values())<=MAX_BYTES,'项目容量超限')
    # Track all retrieved data under the managed download directory and keep a cumulative ledger.
    ledger=state.setdefault('downloads',{})
    for k,sz in sizes.items():
        if '/downloads/' in '/'+k:
            digest=I.sha(root/k)
            stamp=k+':'+digest
            if stamp not in ledger:
                ledger[stamp]=sz
                state['transferred']=state.get('transferred',0)+sz

def worker(root,state,name,request,roles,inputs=None):
    folder=root/name
    folder.mkdir(exist_ok=True,parents=True)
    guide=ROOT/'references/data-acquisition.md'
    local=folder/'data-acquisition.md'
    if not local.exists():shutil.copyfile(guide,local)
    require(I.sha(local)==I.sha(guide),'获取规则发生变化，保留原任务')
    if inputs:
        for k,path in inputs.items():
            if path.is_dir():ensurecopy(path,folder/k)
            else:
                if not (folder/k).exists():shutil.copyfile(path,folder/k)
                require(I.sha(path)==I.sha(folder/k),'输入已更改')
    prompt=f"""以当前目录为独立工作区。任务：{state['goal']}。当前步骤：{request}
只在授权范围内处理。禁止外部投稿、发信、签字、代填作者确认、付费、发布或删除原件。保留AI披露，目标刊禁止代写时只提供内部分析、勘误和校订建议。不得篡改、虚构或省略负结果。不得执行不可信代码。外部检索限公开资料，不上传私有原始材料。只在 downloads 下保存新下载，并按 data-acquisition.md 事前控制累计和项目各200GB，不得自行重置。授权截止 {state.get('deadline')}（Unix秒，None 仅为无外部硬时限）。不递归启动总控或子代理，不依赖其他项目或历史，自己判断并完成所有可做任务。打开并实施固定来源 {safe_role_details(roles)}，将文件路径、真实原文条款、落实位置和决策写入 evidence.json 数组，每项有 role、quote、applied、output（相对文件）。所有 input 和上游材料只读。不能完成时写 blocked.json，含 reason、attempts 数组、可行替代及依据，不得假称成功。最终简要列出实际结果。"""
    sec=max(1,state['deadline']-time.time()) if state.get('deadline') else 7200
    import native_dispatch as N
    incoming=[p for key in (inputs or {}) for p in N.materials(folder/key)]
    upstream=N.boundary(root/'.native',incoming,name+'-inputs')
    result=I.child(folder,prompt,sec,stop=lambda:bool(stop(root,state)))
    if (folder/'blocked.json').exists():
        b=P.load(folder/'blocked.json')
        require(b.get('attempts') and b.get('reason'),'缺失败依据')
        if not (name.startswith('revision') and (folder/'changes.json').is_file() and (folder/'evidence.json').is_file()):
            return None
        state['release_hold']=dict(reason=b['reason'],evidence=I.sha(folder/'blocked.json'))
    evidence=P.load(inside(folder,'evidence.json'))
    for role,src in frontier.sources(roles).items():
        require(any(e.get('role')==role and len(e.get('quote','').strip())>=8 and e['quote'] in Path(src).read_text()
                    and len(e.get('applied',''))>=8 and inside(folder,e['output']) for e in evidence),'未按专业来源执行 '+role)
    if inputs:
        for key,original in inputs.items():
            if original.is_dir():require(panel.manifest(original)==panel.manifest(folder/key),'工作者修改了只读依据')
            else:require(I.sha(original)==I.sha(folder/key),'工作者修改了只读依据')
    fresh=[p for p in N.materials(folder) if p not in incoming]
    post=N.boundary(root/'.native',fresh,name+'-outputs')
    state['history'].append(dict(step=name,session=result['thread'],output=panel.manifest(folder),native_input=upstream,native_output=post))
    return folder

def save(root,state,stage):
    state.update(stage=stage,updated=time.time())
    P.save(root/'autonomy.json',state)

def step(root,s):
    stage=s['stage']
    n=s['round']
    src=root/('snapshot' if n==1 else f'revision{n-1}/snapshot')
    current=root/f'round{n}'
    seconds=max(1,s['deadline']-time.time()) if s.get('deadline') else 10800
    stopped=lambda:bool(stop(root,s))
    if stage=='frontier':
        receipt=frontier.start(root,s['goal'],seconds)
        folder=root/'frontier'
        if not (folder/'candidates.json').exists():
            require((folder/'requests.json').exists(),'查新没有形成候选或补查记录')
            save(root,s,'retrieve')
            return
        rows=shortlist(folder)
        P.save(root/'ranking.json',rows)
        s.update(candidates=rows,frontier=str(folder),frontier_receipt=receipt)
        save(root,s,'experiment')
    elif stage=='retrieve':
        import source_audit as A
        queries=P.load(root/'frontier/requests.json')
        require(isinstance(queries,list) and queries,'缺公开检索词')
        records=[]
        for q in queries[:25]:
            if stopped():raise ValueError('暂停')
            query=q['query']
            require(0<len(query)<200 and '@' not in query,'检索词需为公开主题')
            url='https://api.openalex.org/works?'+A.urlencode(dict(search=query,per_page=10,sort='publication_date:desc'))
            log,data=A.get(url)
            records.append(dict(query=query,receipt=log,records=[A.flatten(x) for x in data.get('results',[])]))
        P.save(root/'public-search.json',records)
        folder=worker(root,s,'retrieved','结合真实检索结果补做前沿调查和候选试验。'+frontier.frontier_prompt(s['day'],s['goal']),
                      ['topic-novelty','literature-discovery'],{'search.json':root/'public-search.json'})
        require(folder,'仍无可用公开材料')
        rows=shortlist(folder)
        P.save(root/'ranking.json',rows)
        s.update(candidates=rows,frontier=str(folder))
        save(root,s,'experiment')
    elif stage=='experiment':
        i=len(s['branches'])
        if i>=len(s['candidates']):
            s['status']='evidence_exhausted'
            return save(root,s,'stopped')
        choice=s['candidates'][i]
        branch=dict(id=uuid.uuid4().hex,parent=s['branches'][-1]['id'] if i else None,question=choice['question'],candidate=choice['id'])
        name='experiment'+str(i+1)
        study=worker(root,s,name,'研究此问题：'+choice['question']+'''。先保存 plan.json（primary、falsifier、validation、exploratory）。高价值题目缺数据时先尝试多个公开来源、适用替代和最小反驳检验。请用终端分别运行 results/analysis.py 和 results/verify.py，独立复算关键数字，存入 results/，有主结果 result.json、实施 analysis.py 和独立 verify.py。verification.json 记录 commands 命令数组、outcome、limits、independent_data（未见过的独立验证数据的相对文件数组，无则留空）。数据来源、早期探索及复用范围写明。保留所有失败与反例。禁止重新利用探索材料冒充独立验证。''',
                ['research-design','data-discovery','data-preparation','analysis-execution','robustness-reproducibility'],{'input':Path(s['frontier'])})
        if not study:
            reason=P.load(root/name/'blocked.json')
            require(len(reason['attempts'])>=2,'尚未充分尝试替代路线')
            branch.update(reason=reason,failed=True)
            s['branches'].append(branch)
            return save(root,s,'experiment')
        plan=inside(study,'plan.json')
        for f in ['results/analysis.py','results/verify.py','results/result.json','verification.json']:inside(study,f)
        require(I.sha(study/'results/analysis.py')!=I.sha(study/'results/verify.py'),'复算代码重复')
        proof=P.load(study/'verification.json')
        require(all(P.load(plan).get(k) for k in ('primary','falsifier','validation')),'缺少预先确定的判别标准')
        receipt=P.load(root/('.receipts-'+name)/'completed.json')
        require(I.sha(receipt['log'])==receipt['log_sha'],'执行记录发生变化')
        with Path(receipt['log']).open() as stream:
            raw=[json.loads(line).get('item',{}) for line in stream if line.strip().startswith('{')]
        success='\n'.join(item.get('command','') for item in raw if item.get('type')=='command_execution' and item.get('exit_code')==0)
        require(all(script in success for script in ('analysis.py','verify.py')),'缺主分析或独立复算成功的真实命令')
        require(len(proof['commands'])>=2 and proof['outcome'] and proof['limits'],'缺真实执行证据')
        trials=set(panel.manifest(Path(s['frontier'])).values())
        for f in proof.get('independent_data',[]):require(I.sha(inside(study,f)) not in trials,'发现数据不可作为独立验证')
        require(plan.stat().st_mtime_ns<=(study/'results/result.json').stat().st_mtime_ns,'检验计划需先于主结果')
        branch.update(failed=False,study=str(study),plan=I.sha(plan),results=panel.manifest(study/'results'))
        s['branches'].append(branch)
        import result_discovery
        signals={str(p.relative_to(study)):result_discovery.scan(p) for p in (study/'results').rglob('*')
                 if p.is_file() and p.suffix.lower() in {'.csv','.tsv','.json','.jsonl'}}
        P.save(study/'signals.json',signals)
        save(root,s,'write')
    elif stage=='write':
        study=Path(s['branches'][-1]['study'])
        require(panel.manifest(study/'results')==s['branches'][-1]['results'],'研究结果版本已变化')
        folder=worker(root,s,'author','''基于真实结果与邻近文献撰写一篇主稿。逐条检验 input/signals.json，记录取舍并依据 scientific-story.md 写明判断变化。主动寻找反例并保留真实科学故事和证据边界。核实匹配期刊、近年同类论文、具体费用和 AI 政策，按实际水平选刊。输出 snapshot/ 下的 paper.docx、paper.txt（与Word正文一致）、venue.json（journal,type,rules,peers 两篇同类研究来源,date,url），图表在 figures 与 tables，核验材料在 data、code 或 support。不得把历史评语、作者自评或其他审稿结果放入 snapshot。只交付内部稿。''',
            ['scientific-visualization','manuscript-writing','journal-intelligence','citation-audit','final-expression'],{'input':study})
        require(folder,'写作受阻，已保留所有依据')
        inside(folder,'snapshot/paper.docx')
        ensurecopy(folder/'snapshot',root/'snapshot')
        save(root,s,'review')
    elif stage=='review':
        receipts=panel.review(src,current,seconds=seconds,stop=stopped)
        tasks=panel.issues(current,src)
        P.save(current/'issues.json',tasks)
        s['unresolved']=[x for x in tasks if x['mandatory']]
        previous=s.get('review_signatures',[])
        signature=I.hashlib.sha256(json.dumps([panel.manifest(src),sorted(x['issue'] for x in s['unresolved'])],sort_keys=True).encode()).hexdigest()
        if signature in previous and s['unresolved']:
            s['status']='no_new_evidence'
            return save(root,s,'stopped')
        s.setdefault('review_signatures',[]).append(signature)
        save(root,s,'final' if receipts['clear'] and not s['unresolved'] else 'revision')
    elif stage=='revision':
        panel.sealed(current,src)
        tasks=panel.issues(current,src)
        inputs={'input':src,'issues.json':current/'issues.json'}
        inputs.update({role+'.md':current/(role+'.md') for role in panel.SEATS})
        if (root/'history-materials').is_dir():inputs['previous']=root/'history-materials'
        folder=worker(root,s,f'revision{n}', '''逐项解决审稿问题，先核查依据和实际影响。补足真实试验或收窄结论，保留未解决项及反证；引文须联网找原文，不能为放行而删除必要论点。保留作者与披露。若期刊限制 AI 起草，不代写，保留原文并输出针对作者的实证修订建议。将新稿、代码与数据放入 snapshot 目录，结构与 input 相同，保留所有未变附件，不带入评语和自评。输出 changes.json 数组，每项含 id 对应 issues、status（fixed、rebutted、open）、reason 及 evidence（当前目录真实文件的相对路径）。同时生成 revision.md 供复审，说明需复核的具体位置。''',
                 ['manuscript-writing','peer-review-response','citation-audit'],inputs)
        require(folder,'返修受阻')
        changes=P.load(inside(folder,'changes.json'))
        require({c['id'] for c in changes}=={x['id'] for x in tasks} and len(changes)==len(tasks),'未逐项回应')
        for c in changes:
            require(c['status'] in ('fixed','rebutted','open') and len(c['reason'])>7,'无修订依据')
            files=c['evidence'] if isinstance(c['evidence'],list) else [c['evidence']]
            require(files,'空证据清单')
            for f in files:inside(folder,f)
        updated=folder/'snapshot'
        require(inside(updated,'paper.docx') and inside(updated,'venue.json'),'缺返修稿')
        s['responses']=dict(version=n,changes=I.sha(folder/'changes.json'),snapshot=panel.manifest(updated))
        pending={c['id'] for c in changes if c['status']=='open'}
        s['unresolved']=[x for x in tasks if x['id'] in pending]
        s['last_error']=None
        if s.get('release_hold'):
            # Unavailable external evidence is not a transient failure. Preserve testable work.
            s['status']='needs_evidence'
        save(root,s,'recheck')
    elif stage=='recheck':
        folder=root/f'revision{n}'
        changes=P.load(folder/'changes.json')
        require(I.sha(folder/'changes.json')==s['responses']['changes'] and
                panel.manifest(folder/'snapshot')==s['responses']['snapshot'],'未绑定的复审版本')
        tasks=panel.issues(current,src)
        by={c['id']:c for c in changes}
        target={role:[dict(x,response=by[x['id']]) for x in tasks if x['role']==role] for role in panel.SEATS}
        target={k:v for k,v in target.items() if v}
        require(target,'缺复审意见')
        updated=folder/'snapshot'
        result=panel.review(updated,root/f'recheck{n}',seconds=seconds,target=target,stop=stopped)
        prior=panel.sealed(current,src)
        require(not {x['thread'] for x in result['seats'].values()} & {x['thread'] for x in prior['seats'].values()},'复审会话不可重复')
        s['unresolved']=[x for x in tasks if x['mandatory'] and (by[x['id']]['status']=='open' or result['seats'][x['role']]['verdict']!='PASS')]
        if s['unresolved'] and (panel.manifest(updated)==panel.manifest(src) or
               all(by[x['id']]['status']=='open' for x in s['unresolved'])):
            s['status']='evidence_exhausted'
            return save(root,s,'stopped')
        s['round']+=1
        if s['unresolved']:
            # Compare the unresolved set, not a fixed quota of editorial rounds.
            if {x['issue'] for x in s['unresolved']}=={x['issue'] for x in s.get('previous',[])}:
                s['status']='no_new_evidence'
                return save(root,s,'stopped')
        s['previous']=s['unresolved']
        save(root,s,'review')
    elif stage=='final':
        panel.verify_submission(current,src/'paper.docx')
        metadata=repair.audit(src/'paper.docx',root/f'final{n}')
        audit=worker(root,s,f'terminal{n}',f'''针对 input/paper.docx 独立执行终稿核查。在本目录的子目录 audit 建立仅 citation-audit 的独立项目。使用 {ROOT}/scripts/workflow.py 的 init、begin、finish、check 命令。打开并逐条核实原文，严格按 publication-check.md 执行，不得上传整稿。把本次 finish.json 相对路径填入 verdict.json 的 citation_receipt。重新核对实际目标刊、文章类型、AI 限制、费用、栏目和资格，不访问投稿账户。把核验依据和证据记录到 venue.md，verdict.json 的 venue_status 填 eligible、unverified 或 ineligible。保持原稿不可变，缺证据写明限制。''',
                     ['citation-audit','journal-intelligence','submission-packaging'],{'input':src,'metadata.json':root/f'final{n}/audit.json'})
        require(audit,'终稿证据不充分')
        decision=P.load(inside(audit,'verdict.json'))
        inside(audit,'venue.md')
        receipt=inside(audit,decision['citation_receipt'])
        import professional_flow as F,capabilities as C
        start=P.load(receipt.with_name('begin.json'))
        finish=P.load(receipt)
        require(start['capability']=='citation-audit' and start['purpose']=='formal','缺正式引文审查')
        F.check(C.load(C.index_path()),start,finish)
        result=finish['publication']
        require(result['paper']['sha256']==I.sha(src/'paper.docx'),'审查稿和交付稿不一致')
        s['delivery']=dict(files=panel.manifest(src),citation_count=len(metadata['rows']),citation_receipt=str(receipt),
                           destination='internal_only',requires=['submission-packaging','external authorization'])
        if not result['clear'] or decision['venue_status']!='eligible':
            s['status']='needs_evidence'
            s['unresolved']=[dict(reason='终稿期刊或引文核验未通过',citation=result,venue=decision['venue_status'])]
        else:s['status']='candidate_only'
        save(root,s,'done')
    else:raise ValueError('没有可派发的活动阶段')

def run(root,goal=None,minutes=None,src=None,once=False):
    root=Path(root).resolve()
    init(root,goal,minutes,src)
    with (root/'scheduler.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        while True:
            s=P.load(root/'autonomy.json')
            if s['status']!='active':return s
            reason=stop(root,s)
            if reason:
                s['pause_reason']=reason
                P.save(root/'autonomy.json',s)
                return s
            s.pop('pause_reason',None)
            old=s['stage']
            try:
                transfer(root,s)
                step(root,s)
                s['attempts'].pop(old+':'+str(s['round']),None)
            except (ValueError,OSError,KeyError,TypeError,TimeoutError) as e:
                if stop(root,s):
                    s['pause_reason']=stop(root,s)
                else:
                    key=old+':'+str(s['round'])
                    s['attempts'][key]=s['attempts'].get(key,0)+1
                    s['last_error']=str(e)
                    if s['attempts'][key]>=3:s['status']='needs_recovery'
                P.save(root/'autonomy.json',s)
                if not once and s['status']=='active' and not stop(root,s):
                    time.sleep(2)
                    continue
                return s
            if once or s['status']!='active':return s

def next_actions(root,s):
    if stop(root,s) or s['status']!='active':return []
    return [dict(stage=s['stage'],round=s['round'],mode='resume' if s.get('attempts') else 'continue')]

def dispatch(a):
    import recovery44
    root=Path(a.root).resolve()
    if a.op=='watch':return recovery44.install(root)
    if a.op=='unwatch':return recovery44.remove(root)
    if a.op=='auto':
        if not a.snapshot and not (root/'autonomy.json').is_file() and root.is_dir() and any(root.iterdir()):
            root=Path.home()/'Documents/工作成果/02 学术科研'/('自主研究-'+time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6])
        s=init(root,a.goal,a.minutes,Path(a.snapshot).resolve() if a.snapshot else None)
        if a.watch:
            return dict(project=str(root),**recovery44.install(root))
    else:
        require((root/'autonomy.json').is_file(),'未初始化自主研究，不能自动扩大旧项目范围')
        if a.op=='pause':
            (root/'PAUSE').touch()
            return dict(paused=str(root))
        if a.op=='resume':
            if (root/'PAUSE').exists():(root/'PAUSE').rename(root/('pause-'+uuid.uuid4().hex))
            with P.locked(root/'autonomy.json'):
                state=P.load(root/'autonomy.json')
                if state['status']=='needs_recovery':
                    state.update(status='active',attempts={})
                    P.save(root/'autonomy.json',state)
                elif state['status']=='needs_evidence' and state['stage']=='recheck':
                    supplement=root/'new-evidence'
                    require(supplement.is_dir() and panel.manifest(supplement),'需新的实际依据，保留原阻塞')
                    prior=state.get('supplements',[])
                    evidence=panel.manifest(supplement)
                    require(evidence not in prior,'没有新的实质材料')
                    state.setdefault('supplements',[]).append(evidence)
                    updated=root/('revision'+str(state['round']))/'snapshot'
                    ensurecopy(supplement,updated/'support'/('supplement'+str(len(prior))))
                    state['responses']['snapshot']=panel.manifest(updated)
                    state['status']='active'
                    state.pop('release_hold',None)
                    P.save(root/'autonomy.json',state)
    state=run(root,once=a.once or a.op=='tick')
    return dict(project=str(root),status=state['status'],stage=state['stage'],reason=stop(root,state) or state.get('release_hold',{}).get('reason'),
                next=next_actions(root,state),last_error=state.get('last_error'),round=state['round'])
