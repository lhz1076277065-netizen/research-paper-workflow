"""Persistent local conductor. Only an explicit research request starts a project.
Workers may prepare a candidate. This entry never submits, signs or pays.
"""
import contextlib,datetime,fcntl,json,math,os,shutil,signal,subprocess,sys,time,uuid
from pathlib import Path
import phase_control as P
import independent as I
from independent import require
import frontier, panel, repair, research47
import review46 as R

WEIGHTS=(25,20,15,15,15,10)
MAX_BYTES=200_000_000_000
ROOT=Path(__file__).resolve().parents[1]
def inside(folder,rel):
    p=(folder/rel).resolve()
    require(p.is_relative_to(folder.resolve()) and p.is_file() and p.stat().st_size,'无有效成果 '+str(rel))
    return p

def shortlist(folder,minimum=2):
    rows=P.load(folder/'candidates.json')
    require(isinstance(rows,list) and len(rows)>=minimum,'需比较多个可区分的方向')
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

def init(root,goal,minutes=None,src=None,final_scope=False):
    root=Path(root).resolve()
    require(root not in (Path('/'),Path.home()),'只允许独立项目')
    root.mkdir(parents=True,exist_ok=True)
    statefile=root/'autonomy.json'
    with P.locked(statefile):
        if statefile.exists():
            state=P.load(statefile)
            if src is not None:
                require(state.get('input') and panel.manifest(Path(src))==state['input'],
                        '本项目已绑定其他输入，原项目按现有版本续作，独立研究须另设目录')
            require(not final_scope or state.get('final_scope'),'已有项目不自动扩大审稿范围，按原审稿链执行 recheck')
            require(not goal or state['goal']==goal,'另一个任务已占用，不能覆盖')
            return state
        if src is not None:
            require(not root.is_relative_to(Path(src).resolve()),'研究目录不得位于输入快照内')
        require(not (root/'.research-v4/project.json').exists(),'已有旧项目须先恢复，或指定新的独立验收目录')
        require(minutes is None or (minutes>0 and math.isfinite(minutes)),'预算无效')
        now=time.time()
        state=dict(version='4.9.2',day=datetime.date.today().isoformat(),goal=goal or '从零自主开展一项研究，完成一篇有发表价值的论文',
                   created=now,deadline=now+minutes*60 if minutes else None,branches=[],history=[],
                   stage='review' if src else 'frontier',round=1,status='active',interventions=0,transferred=0,
                   unresolved=[],attempts={},final_scope=final_scope,scope='existing_manuscript' if src else 'autonomous_research')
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
在研究、写作、审查和返修中读取 {ROOT}/references/verification46.md。按 {ROOT}/scripts/workflow.py begin 给出的 science46 和 publication_check 对应模板逐项提供真实核验证据。未核实项保留为待证。按研究类型先检验最强竞争解释和证据边界。数值研究核对适用基线、单位与稳健性，非数值研究核对材料来源、论证步骤与反例。论断或分母变化需同步标题、摘要、附信、正文、图表和引文。核引要通过合法联网逐篇核身份、原文上下文、论断方向与对象，缺原文不能以摘要充当通过。只在授权范围内处理。禁止外部投稿、发信、签字、代填作者确认、付费、发布或删除原件。保留AI披露，目标刊禁止代写时只提供内部分析、勘误和校订建议。不得篡改、虚构或省略负结果。不得执行不可信代码。外部检索限公开资料，不上传私有原始材料。只在 downloads 下保存新下载，并按 data-acquisition.md 事前控制累计和项目各200GB，不得自行重置。授权截止 {state.get('deadline')}（Unix秒，None 仅为无外部硬时限）。不递归启动总控或子代理，不依赖其他项目或历史，自己判断并完成所有可做任务。打开并实施固定来源 {safe_role_details(roles)}，将文件路径、真实原文条款、落实位置和决策写入 evidence.json 数组，每项有 role、quote、applied、output（相对文件）。所有 input 和上游材料只读。不能完成时写 blocked.json，含 reason、attempts 数组、可行替代及依据，不得假称成功。最终简要列出实际结果。"""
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

def revision_folder(root,state,n):
    """Retain the first draft and its immutable, scope-limited repair separately."""
    return root/('revision'+str(n)+('-bounded' if str(n) in state.get('bounded_revisions',[]) else ''))

def screen_scope(state,folder):
    import science46,scientific_story,re
    branch=(state.get('branches') or [{}])[-1]
    limits=branch.get('science',{}).get('limitations',[])
    conflicts=[]
    if not limits:return conflicts
    src=folder/'snapshot'
    inside(folder,'snapshot/paper.docx')
    for f in src.rglob('*'):
        if not f.is_file() or f.suffix.lower() not in science46.TEXT:continue
        rel=f.relative_to(src)
        if rel.parts[0] in ('sources','code','data'):continue
        if f.stem!='paper' and not re.search('caption|cover[_ -]?letter|legend|abstract|highlights|图注|附信|投稿信',f.stem,re.I):continue
        require(not f.is_symlink(),'声明检查不允许外部链接')
        found=science46.scan_text(scientific_story.read(f),limits)
        conflicts.extend(dict(file=str(rel),**x) for x in found)
    return conflicts

def bounded_snapshot(root,state,folder,revision=None):
    flags=screen_scope(state,folder)
    if not flags:return folder
    name=folder.name+'-bounded'
    instructions=root/(name+'.json')
    if instructions.exists():require(P.load(instructions)==flags,'修订范围或附件已变更')
    else:P.save(instructions,flags)
    inputs={'draft':folder/'snapshot','conflicts.json':instructions}
    if revision is not None:inputs['previous-changes.json']=inside(folder,'changes.json')
    repaired=worker(root,state,name,
        '仅收窄 conflicts.json 涉及的无证据主张，按原稿规则同步更新正文、图注、摘要和附信。保留数据、不利结果、引文及作者条件。'
        '输出全套 snapshot 文件。若有 previous-changes.json，保持全部问题 ID，另附 changes.json 逐条写明最新依据。'
        '不允许代写时用 blocked.json 说明并保留原件。',['manuscript-writing','manuscript-review'],inputs)
    require(repaired and not screen_scope(state,repaired),'仍有主张超出研究证据，请补实验或保留明确限制')
    before=panel.manifest(folder/'snapshot');after=panel.manifest(repaired/'snapshot')
    require(set(before)==set(after),'不能遗漏或增加受审材料')
    for key,value in before.items():
        if key.startswith(('code/','data/','sources/')) or key=='venue.json':
            require(after[key]==value,'收窄主张不得修改原始证据或期刊')
    if revision is not None and str(revision) not in state.setdefault('bounded_revisions',[]):
        state['bounded_revisions'].append(str(revision))
    return repaired

def experiment_check(plan,result):
    import science46
    science46.validate_plan(plan.get('science'))
    require(plan.get('kind') in ('quantitative','qualitative'),'需在试验前声明研究类型')
    if plan['kind']=='qualitative':
        require(not any(k in result for k in ('variants','partitions','estimate','optimization','control')),
                '数值结果不能用非数值路径放行')
        return science46.qualitative(result)
    return science46.evaluate(result)

def revision_tasks(state,current,src):
    path=current/'issues.json'
    if state.get('review_tasks_sha'):
        require(I.sha(path)==state['review_tasks_sha'],'审稿任务被替换')
        return P.load(path)
    # Retain legacy response IDs only when the original report and exact line agree.
    old=P.load(path)
    now=panel.issues(current,src)
    ledger=state.setdefault('review_ledger',{})
    for item in now:
        prior=next((x for x in old if x.get('report_sha')==item['report_sha'] and
                    x.get('role')==item['role'] and x.get('issue')==item['issue']),None)
        if prior:item['id']=prior['id']
        item['round']=current.name
        ledger[item['id']]=item
    return now

def step(root,s):
    stage=s['stage']
    n=s['round']
    src=root/'snapshot' if n==1 else revision_folder(root,s,n-1)/'snapshot'
    current=root/s.get('review_parent',f'round{n}')
    if stage in ('final','acceptance') and s.get('last_review'):
        src=revision_folder(root,s,n)/'snapshot'
        current=Path(s['last_review'])
    limit=panel.followup_limit(root) if stage in ('review','revision','recheck','acceptance') else 2
    if stage in ('review','revision','recheck') and n>limit:
        s['status']='review_limit'
        return save(root,s,'stopped')
    if stage=='review' and n>1:
        s['status']='needs_evidence'
        return save(root,s,'stopped')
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
        research47.rank(root,s,folder,rows,receipt)
        save(root,s,'experiment' if s['candidates'] else 'stopped')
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
        receipt=P.load(root/'.receipts-retrieved/completed.json')
        research47.rank(root,s,folder,rows,receipt)
        save(root,s,'experiment' if s['candidates'] else 'stopped')
    elif stage=='experiment':
        prior=s.get('screening',{}).get('prior_branches',0)
        i=len(s['branches'])-prior
        if i>=len(s['candidates']):
            s['status']='evidence_exhausted'
            return save(root,s,'stopped')
        if not s.get('screening') and s.get('previous_version'):
            # Do not retroactively change a completed study. Check only unstarted candidates.
            require(not (root/('experiment'+str(i+1))).exists(),'检测到在途旧试验，先核实原始执行记录')
            remaining=s['candidates'][i:]
            P.save(root/'remaining47.json',remaining)
            folder=worker(root,s,'screen47','对 remaining.json 中的候选补做设计预审，保留 id 和原问题。'+frontier.frontier_prompt(s['day'],s['goal']),
                          ['topic-novelty','research-design'],{'remaining.json':root/'remaining47.json','previous':Path(s['frontier'])})
            require(folder,'需补做预实验')
            rows=shortlist(folder,minimum=1)
            require({(x['id'],x['question']) for x in rows}=={(x['id'],x['question']) for x in remaining},'旧候选发生变化')
            research47.rank(root,s,folder,rows,P.load(root/'.receipts-screen47/completed.json'))
            s['screening']['prior_branches']=i
            return save(root,s,'experiment' if s['candidates'] else 'stopped')
        choice=s['candidates'][i]
        research47.frozen(root,s,choice)
        branch=dict(id=uuid.uuid4().hex,parent=s['branches'][-1]['id'] if i else None,question=choice['question'],candidate=choice['id'])
        name='experiment'+str(prior+i+1)
        study=worker(root,s,name,'在 plan.json 写 candidate 为 '+choice['id']+'，kind 和 science 原样使用 input/candidates.json 中本项的 screen.kind 和 screen.plan。仅研究此问题：'+choice['question']+'''。先保存 plan.json（primary、falsifier、validation、exploratory、kind 和 science）。kind 为 quantitative 或 qualitative。science 含 claim、unit、independence、baseline、falsifier，五项须不同，说明主张、独立单位与依赖、最简单对照和可能推翻主张的结果。定量研究的 results/result.json 必须直接满足 science46.evaluate 的 science-results-1 模式，先读 verification46.md 与 science46.py，主设定及合理替代各含 label、estimate、baseline，记录方向、真实分组或样本依赖、复算层级、限制、独立复算值、容差和应失败负例。不得复制样例数值。只有非数值研究可用 science-qualitative-1 模式，explanation、rival、counterexample、limit 需分别给出可查依据和边界。高价值题目缺数据时先尝试多个公开来源、适用替代和最小反驳检验。请用两个独立终端命令 python3 results/analysis.py 和 python3 results/verify.py 直接运行。定量与混合研究独立复算关键数字。纯非数值研究用脚本分别提取和追溯证据来源、原文及反例，保留对竞争解释的实质检验，不要求虚构估计量。存入 results/，有主结果 result.json、实施 analysis.py 和独立 verify.py。verification.json 记录 commands 命令数组、outcome、limits、independent_data（未见过的独立验证数据的相对文件数组，无则留空）。数据来源、早期探索及复用范围写明。保留所有失败与反例。禁止重新利用探索材料冒充独立验证。''',
                ['research-design','data-discovery','data-preparation','analysis-execution','robustness-reproducibility'],{'input':Path(s['frontier'])})
        if not study:
            reason=P.load(root/name/'blocked.json')
            require(len(reason['attempts'])>=2,'尚未充分尝试替代路线')
            branch.update(reason=reason,failed=True)
            s['branches'].append(branch)
            return save(root,s,'experiment')
        plan=inside(study,'plan.json')
        research47.validate_choice(choice,P.load(plan))
        for f in ['results/analysis.py','results/verify.py','results/result.json','verification.json']:inside(study,f)
        require(I.sha(study/'results/analysis.py')!=I.sha(study/'results/verify.py'),'复算代码重复')
        proof=P.load(study/'verification.json')
        require(all(P.load(plan).get(k) for k in ('primary','falsifier','validation')),'缺少预先确定的判别标准')
        receipt=P.load(root/('.receipts-'+name)/'completed.json')
        require(all(research47.executed(receipt,'results/'+f+'.py') for f in ('analysis','verify')),
                '缺主分析或独立复算成功的真实命令')
        branch.update(receipt=I.sha(root/('.receipts-'+name)/'completed.json'),verification=I.sha(study/'verification.json'))
        require(isinstance(proof['commands'],list) and len(proof['commands'])>=2 and proof['outcome'] and proof['limits'],'缺真实执行证据')
        trials=set(panel.manifest(Path(s['frontier'])).values())
        for f in proof.get('independent_data',[]):require(I.sha(inside(study,f)) not in trials,'发现数据不可作为独立验证')
        require(plan.stat().st_mtime_ns<=(study/'results/result.json').stat().st_mtime_ns,'检验计划需先于主结果')
        if s.get('version') in ('4.6.0','4.6.1','4.6.2','4.7.0','4.8.0','4.9.0','4.9.1','4.9.2'):
            decision=experiment_check(P.load(plan),P.load(study/'results/result.json'))
            P.save(study/'limitations.json',decision)
            branch['science']=decision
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
        if 'science' in s['branches'][-1]:
            require(I.sha(study/'plan.json')==s['branches'][-1]['plan'] and
                    P.load(study/'limitations.json')==s['branches'][-1]['science'],'反证计划或结论限制有变更')
        folder=worker(root,s,'author','''基于真实结果与邻近文献撰写一篇主稿。逐项核对 input/limitations.json（如有），不得将方向反转或对照未胜出的分析写成全局增益。逐条检验 input/signals.json，记录取舍并依据 scientific-story.md 写明判断变化。主动寻找反例并保留真实科学故事和证据边界。核实匹配期刊、近年同类论文、具体费用和 AI 政策，按实际水平选刊。输出 snapshot/ 下的 paper.docx、paper.txt（与Word正文一致）、venue.json（journal,type,section,route 为 regular 或 special,collection 为特刊名或 none,rules,peers 两篇同类研究来源,date,url），图表在 figures 与 tables，核验材料在 data、code 或 support。沿用研究计划，纯非数值研究在 venue.json 标明 study_kind 为 qualitative，材料须含可定位的原文及反例。含数值主张须走定量核查。不得把历史评语、作者自评或其他审稿结果放入 snapshot。只交付内部稿。''',
            ['scientific-visualization','manuscript-writing','journal-intelligence','citation-audit','final-expression'],{'input':study})
        require(folder,'写作受阻，已保留所有依据')
        inside(folder,'snapshot/paper.docx')
        if 'science' in s['branches'][-1]:
            require((P.load(study/'plan.json')['kind']=='qualitative')==
                    (P.load(inside(folder,'snapshot/venue.json')).get('study_kind')=='qualitative'),'写作不得替换研究类型')
        folder=bounded_snapshot(root,s,folder)
        ensurecopy(folder/'snapshot',root/'snapshot')
        s['authored_snapshot']=panel.manifest(root/'snapshot')
        save(root,s,'review')
    elif stage=='review':
        expected=s.get('input') or s.get('authored_snapshot')
        require(not expected or expected==panel.manifest(src),'首审前原稿或附件已变')
        receipts=panel.review(src,current,seconds=seconds,stop=stopped)
        panel.sealed(current,src)
        ledger=s.setdefault('review_ledger',{})
        pending=R.update_ledger(ledger,receipts['seats'],{},panel.manifest(src),current.name)
        tasks=R.actionable(pending)
        s['author_pending']=[x for x in pending if R.human_only(x)]
        P.save(current/'issues.json',tasks)
        s['review_tasks_sha']=I.sha(current/'issues.json')
        s['unresolved']=pending
        if pending and not tasks:
            s['status']='awaiting_author'
            return save(root,s,'stopped')
        previous=s.get('review_signatures',[])
        signature=I.hashlib.sha256(json.dumps([panel.manifest(src),sorted(x['issue'] for x in s['unresolved'])],sort_keys=True).encode()).hexdigest()
        if signature in previous and s['unresolved']:
            s['status']='no_new_evidence'
            return save(root,s,'stopped')
        s.setdefault('review_signatures',[]).append(signature)
        save(root,s,'final' if receipts['clear'] and not s['unresolved'] else 'revision')
    elif stage=='revision':
        seal=P.load(current/'frozen.json')
        panel.sealed(current,src,None if seal['first_round'] else list(seal['seats']))
        tasks=revision_tasks(s,current,src)
        if not R.actionable(tasks):
            s['status']='awaiting_author' if any(R.human_only(t) for t in tasks) else 'needs_evidence'
            return save(root,s,'stopped')
        inputs={'input':src,'issues.json':current/'issues.json'}
        inputs.update({role+'.md':current/(role+'.md') for role in seal['seats']})
        if (root/'history-materials').is_dir():inputs['previous']=root/'history-materials'
        folder=worker(root,s,f'revision{n}', '''逐项解决审稿问题，先核查依据和实际影响。补足真实试验或收窄结论，保留未解决项及反证；引文须联网找原文，不能为放行而删除必要论点。保留作者与披露。若期刊限制 AI 起草，不代写，保留原文并输出针对作者的实证修订建议。将新稿、代码与数据放入 snapshot 目录，结构与 input 相同，保留所有未变附件，不带入评语和自评。输出 changes.json 数组，每项含 id 对应 issues、status（fixed、rebutted、open）、reason 及 evidence（当前目录真实文件的相对路径，解决或反驳须含至少一项 snapshot/ 内可独立审阅的文件，附具体依据和位置）。无法确认的作者责任、声明和外部条件保留 open，禁止替作者确认。同时生成 revision.md 供复审，说明需复核的具体位置。''',
                 ['manuscript-writing','peer-review-response','citation-audit'],inputs)
        require(folder,'返修受阻')
        folder=bounded_snapshot(root,s,folder,n)
        changes=P.load(inside(folder,'changes.json'))
        require({c['id'] for c in changes}=={x['id'] for x in tasks} and len(changes)==len(tasks),'未逐项回应')
        for c in changes:
            require(c['status'] in ('fixed','rebutted','open') and len(c['reason'])>7,'无修订依据')
            files=c['evidence'] if isinstance(c['evidence'],list) else [c['evidence']]
            require(files,'空证据清单')
            for f in files:inside(folder,f)
        updated=folder/'snapshot'
        require(inside(updated,'paper.docx') and inside(updated,'venue.json'),'缺返修稿')
        require(not any(p.is_symlink() for p in updated.rglob('*')),'修订证据禁止使用外链')
        s['responses']=dict(version=n,changes=I.sha(folder/'changes.json'),snapshot=panel.manifest(updated))
        # An author's response does not close an issue until it is signed off.
        s['unresolved']=s.get('author_pending',[])+list(tasks)
        s['last_error']=None
        if s.get('release_hold'):
            # Unavailable external evidence is not a transient failure. Preserve testable work.
            s['status']='needs_evidence'
        save(root,s,'recheck')
    elif stage=='recheck':
        folder=revision_folder(root,s,n)
        changes=P.load(folder/'changes.json')
        require(I.sha(folder/'changes.json')==s['responses']['changes'] and
                panel.manifest(folder/'snapshot')==s['responses']['snapshot'],'未绑定的复审版本')
        tasks=revision_tasks(s,current,src)
        updated=folder/'snapshot'
        by={c['id']:dict(c) for c in changes}
        for c in by.values():
            evidence=c['evidence'] if isinstance(c['evidence'],list) else [c['evidence']]
            files=[inside(folder,x) for x in evidence]
            c['proof']={str(f.relative_to(updated)):I.sha(f) for f in files if f.is_relative_to(updated)}
            require(c['status']=='open' or c['proof'],'核销须提供受审快照内的修改依据')
        snapshot=panel.manifest(updated)
        target={}
        for x in R.actionable(tasks):
            change=by[x['id']]
            if change['status']!='open':
                target.setdefault(x['role'],[]).append(dict(x,response=change))
        if not target:
            s['status']='needs_evidence'
            return save(root,s,'stopped')
        if snapshot==panel.manifest(src):
            s['status']='no_new_evidence'
            s['unresolved']=[x for x in s['review_ledger'].values() if x['mandatory'] and x['status'] not in ('fixed','rebutted')]
            return save(root,s,'stopped')
        if (s.get('final_scope') and not s.get('author_pending') and all(c['status']!='open' for c in changes)
                and not any(x.get('author_confirmation') for x in tasks)):
            target=panel.for_acceptance(target,snapshot)
        follow=root/f'recheck{n}'
        # Bind automatic rechecks to the same verifiable lineage as manual rechecks.
        import professional_flow as F,supervision
        follow.mkdir(exist_ok=True)
        material=current/'recheck-target.json'
        marker=follow/'review-lineage.json'
        if material.exists():require(P.load(material)==target,'复审派单已变')
        else:F.save_new(material,target)
        lineage=dict(parent=str(current),seal=F.ref(current/'frozen.json'),source=F.ref(material))
        if marker.exists():require(P.load(marker)==lineage,'复审来源不匹配')
        else:F.save_new(marker,lineage)
        result=panel.review(updated,follow,seconds=seconds,target=target,stop=stopped)
        panel.review_chain(follow)
        traces={r:supervision.trace_status(follow,r,item) for r,item in result['seats'].items()}
        ledger=s.setdefault('review_ledger',{})
        s['unresolved']=R.update_ledger(ledger,result['seats'],target,snapshot,follow.name,traces)
        pending=s['unresolved']
        s['author_pending']=[x for x in pending if R.human_only(x)]
        remaining=R.actionable(pending)
        s['last_review']=str(follow)
        s['review_rounds_used']=n
        if not pending and not panel.final_scope(target) and s.get('final_scope') and n<limit:
            return save(root,s,'acceptance')
        if not pending and panel.final_scope(target,snapshot):
            assessment=R.summarize(list(reversed(panel.review_chain(follow)['rounds'])),updated/'paper.docx')
            if assessment['review_ready']:
                return save(root,s,'final')
            s['status']='needs_evidence'
            s['last_error']=str(assessment['problems'])
            return save(root,s,'stopped')
        # A targeted pass cannot certify the whole revised manuscript.
        if not remaining or n>=limit or snapshot==panel.manifest(src):
            s['status']=('awaiting_author' if pending and not remaining else
                         'targeted_review_complete' if not pending else
                         'review_limit' if n>=limit else 'no_new_evidence')
            return save(root,s,'stopped')
        # Carry the sealed review chain forward. Never fall back to another full panel.
        s['review_parent']=follow.name
        P.save(follow/'issues.json',remaining)
        s['review_tasks_sha']=I.sha(follow/'issues.json')
        s['round']=n+1
        save(root,s,'revision')
    elif stage=='acceptance':
        require(s.get('final_scope') is True and s.get('last_review') and
                not (s.get('author_pending') or s.get('unresolved') or s.get('release_hold')),
                '缺完整验收授权或仍有未决条件')
        next_round=len(panel.review_chain(current)['rounds'])
        follow=root/f'recheck{next_round}'
        if next_round>limit:
            book=root/'.rpw-review-budget.json'
            if not book.is_file() or str(follow) not in P.load(book):raise panel.ReviewHold('复审额度已用尽')
        result=panel.complete_same_version(current,src,follow,authorized=s['final_scope'],seconds=seconds,stop=stopped)
        audit=result['review_status']
        s.update(last_review=str(follow),review_rounds_used=next_round,unresolved=audit['unresolved'],
                 author_pending=audit['author_items'])
        if audit['review_ready']:return save(root,s,'final')
        s.update(status='review_limit',last_error=str(audit['problems'] or audit['latest']['roles']))
        return save(root,s,'stopped')
    elif stage=='final':
        require(not s['unresolved'] and not any(x['mandatory'] and x['status'] not in ('fixed','rebutted')
            for x in s.get('review_ledger',{}).values()),'发现尚未逐项复核的意见')
        require(panel.manifest(src)==P.load(current/'snapshot.json'),'审后稿件或附件已变，不能进入终检')
        panel.verify_submission(current,src/'paper.docx')
        metadata=repair.audit(src/'paper.docx',root/f'final{n}')
        audit=worker(root,s,f'terminal{n}',f'''针对 input/paper.docx 独立执行终稿核查。先读 {ROOT}/references/upgrade47.md，按其中的一致性协议在本目录生成 consistency.json，在 verdict.json 的 material_conflicts 数组记录所有仍未解决的材料差异和位置，确无差异填空数组，逐项比对所有材料，运行 consistency --root input --manifest consistency.json。在本目录的子目录 audit 建立仅 citation-audit 的独立项目。使用 {ROOT}/scripts/workflow.py 的 init、begin、finish、check 命令。打开并逐条核实原文，严格按 publication-check.md 执行，不得上传整稿。把本次 finish.json 相对路径填入 verdict.json 的 citation_receipt。在本 terminal 工作目录内另建独立期刊核验目录，按当前 workflow.py init --steps journal-intelligence、begin journal-intelligence、finish 和 check 流程联网打开官方公开 URL，重新核对实际目标刊、文章类型、AI 限制、费用、栏目、特刊范围、邀请限制、日期和资格。在 verdict.json 增加 venue_receipt，值为相对于本 terminal 根目录、指向这次 journal-intelligence 核验 finish.json 的文件路径。无法核验则保留 unverified 和具体缺口。只核验公开规则，禁止进入投稿系统。把核验依据和证据记录到 venue.md，verdict.json 的 venue_status 填 eligible、unverified 或 ineligible。保持原稿不可变，缺证据写明限制。''',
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
        import delivery46
        checks=delivery46.automatic(root,s,src,current)
        s['delivery']['checks']=checks
        if not result['clear'] or decision['venue_status']!='eligible' or checks.get('readiness') is not True:
            s['status']='needs_evidence'
            s['unresolved']=[dict(reason='终稿交付条件、期刊或引文核验未通过',citation=result,venue=decision['venue_status'],delivery_ready=checks.get('readiness'))]
        else:s['status']='candidate_only'
        save(root,s,'done')
    else:raise ValueError('没有可派发的活动阶段')

def run(root,goal=None,minutes=None,src=None,once=False):
    root=Path(root).resolve()
    if (root/'autonomy.json').is_file():
        previous=P.load(root/'autonomy.json')
        if previous.get('version')!='4.9.2':return dict(previous,status='resume_required')
    init(root,goal,minutes,src)
    with (root/'scheduler.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        while True:
            s=P.load(root/'autonomy.json')
            if s['status']!='active':return s
            if s.get('version')!='4.9.2':
                return dict(s,status='resume_required')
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
            except panel.ReviewHold as e:
                s.update(status='review_limit',last_error=str(e))
                save(root,s,'stopped')
                return s
            except (ValueError,OSError,KeyError,TypeError,TimeoutError) as e:
                if stop(root,s):
                    s['pause_reason']=stop(root,s)
                else:
                    key=old+':'+str(s['round'])
                    s['attempts'][key]=s['attempts'].get(key,0)+1
                    s['last_error']=str(e)
                    if old in ('review','recheck','acceptance') or s['attempts'][key]>=3:s['status']='needs_recovery'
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
    if a.op=='watch':
        require(P.load(root/'autonomy.json').get('version')=='4.9.2','旧项目需先明确恢复')
        return recovery44.install(root)
    if a.op=='unwatch':return recovery44.remove(root)
    if a.op=='auto':
        if not a.snapshot and not (root/'autonomy.json').is_file() and root.is_dir() and any(root.iterdir()):
            raise ValueError('当前目录非空。先核对已有项目并续作，新研究请用 --root 指定独立空目录')
        s=init(root,a.goal,a.minutes,Path(a.snapshot).resolve() if a.snapshot else None,final_scope=getattr(a,'final_scope',False))
        if s['version']!='4.9.2':
            require(not a.watch,'旧项目需明确恢复后才能启用后台调度')
            return dict(project=str(root),status='resume_required',stage=s['stage'],next=['resume'])
        if a.watch:
            return dict(project=str(root),**recovery44.install(root))
    else:
        require((root/'autonomy.json').is_file(),'未初始化自主研究，不能自动扩大旧项目范围')
        if a.op=='pause':
            (root/'PAUSE').touch()
            return dict(paused=str(root))
        if a.op=='resume':
            import continuity47
            with (root/'scheduler.lock').open('a') as lock, P.locked(root/'autonomy.json'):
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                state=P.load(root/'autonomy.json')
                report=continuity47.adopt(root,state)
                if getattr(a,'final_scope',False):
                    state['final_scope']=True
                if (state.get('final_scope') and state['status']=='targeted_review_complete'
                        and state.get('last_review') and state.get('review_rounds_used',state['round'])<panel.followup_limit(root)
                        and not (state.get('author_pending') or state.get('unresolved') or state.get('release_hold'))):
                    state.update(status='active',stage='acceptance')
                    P.save(root/'autonomy.json',state)
                elif state['status']=='needs_recovery':
                    state.update(status='active',attempts={})
                    P.save(root/'autonomy.json',state)
                elif state['status']=='needs_evidence' and state['stage']=='recheck':
                    supplement=root/'new-evidence'
                    require(supplement.is_dir() and panel.manifest(supplement),'需新的实际依据，保留原阻塞')
                    prior=state.get('supplements',[])
                    evidence=panel.manifest(supplement)
                    require(evidence not in prior,'没有新的实质材料')
                    state.setdefault('supplements',[]).append(evidence)
                    updated=revision_folder(root,state,state['round'])/'snapshot'
                    ensurecopy(supplement,updated/'support'/('supplement'+str(len(prior))))
                    state['responses']['snapshot']=panel.manifest(updated)
                    state['status']='active'
                    state.pop('release_hold',None)
                    P.save(root/'autonomy.json',state)
                P.save(root/'autonomy.json',state)
                if (root/'PAUSE').exists():(root/'PAUSE').rename(root/('pause-'+uuid.uuid4().hex))
    state=run(root,once=a.once or a.op=='tick')
    return dict(project=str(root),continuity=report if a.op=='resume' else None,status=state['status'],stage=state['stage'],reason=stop(root,state) or state.get('release_hold',{}).get('reason'),
                next=next_actions(root,state),last_error=state.get('last_error'),round=state['round'])
