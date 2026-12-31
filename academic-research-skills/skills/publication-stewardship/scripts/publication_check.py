"""Bind per-citation evidence and journal routing to the current submission version."""
from pathlib import Path
import json,re,datetime
from urllib.parse import urlsplit
import source_audit as A
import citation46 as Q
import professional_flow as F
import capabilities as C
import scientific_story as Story

CITE='citation-audit'
JOURNAL='journal-intelligence'
PACKAGE='submission-packaging'
REVIEW='manuscript-review'
GUIDE=Path(__file__).resolve().parents[1]/'references/publication-check.md'
def need(ok,msg):
    if not ok:raise ValueError('投稿核查 · '+msg)
def choose(start,a):
    choices=[Path(r['path']) for r in start['inputs'] if Path(r['path']).suffix.lower() in ('.docx','.md','.txt','.tex','.pdf')]
    if a.paper:
        p=Path(a.paper).resolve()
        need(p in choices,'--paper 必须同时列入 --input')
        return p
    for p in choices:
        try:
            if p.suffix.lower()!='.pdf' and re.search(r'(?im)^\s*(?:#+\s*)?(?:\d+[ .]*)?(?:references|bibliography|参考文献)\s*[:：]?\s*$',A.extract(p)):
                return p
        except (ValueError,OSError,UnicodeError):continue
    return choices[0] if choices else None

def prepare(start,a,template):
    k=start['capability']
    if k not in (CITE,REVIEW,PACKAGE,JOURNAL) or a.excerpt:return {}
    d=Path(start['v4']['dir'])
    spec={'verification':'4.6','guide':F.ref(GUIDE),'offline':bool(a.offline)}
    if k!=JOURNAL:
        paper=choose(start,a)
        if not paper and k==REVIEW:return {}
        need(paper,'请绑定全文 --input 和 --paper')
        spec['paper']=F.ref(paper)
        if k!=PACKAGE:
            try:_,refs=A.records(A.extract(paper))
            except A.NumberingError:raise
            except (ValueError,UnicodeError):
                if k==REVIEW and paper.suffix.lower()!='.pdf' and len(A.extract(paper))<500:return {}
                refs=[]
            spec['claim_policy']='per_statement'
            spec['source_scope']='check_excerpts'
            spec['count']=len(refs)
            spec['ledger']=str(d/'references.json')
            spec['cache']=str(d/'lookups')
            if a.bibliography_cache:
                spec['seed_cache']=str(Path(a.bibliography_cache).resolve())
            template['references']=spec['ledger']
    if k in (JOURNAL,PACKAGE):
        start['v4']['venue_scope']=True
        spec['official_urls']=a.official or []
        spec['rules_file']=str(d/'venue-live.json')
        template['venue']=dict(journal='',article_type='',section='',collection='',route='',scope_fit='',eligibility='',
                               rules=[],form=None,author_evidence=[],deadline='',verdict='unverified')
        template['venue']['policy_checks']={key:dict(status='unknown',rule=None,excerpt='',basis='') for key in Q.VENUE}
    if k==PACKAGE:
        template['citation_receipt']=''
        template['panel_root']=''
    start['v4']['publication']=spec
    return dict(publication=spec,mandatory_guide=str(GUIDE))

def age(ts):
    now=datetime.datetime.now(datetime.timezone.utc)
    return (now-datetime.datetime.fromisoformat(ts)).total_seconds()

def fetch_rules(start):
    spec=start['v4']['publication']
    dest=Path(spec['rules_file'])
    if not dest.exists():
        pages=[] if spec['offline'] else [A.public_text(url,dest.parent/'rules') for url in spec['official_urls']]
        F.save_new(dest,dict(pages=pages,checked=A.now(),next='逐项核验官网规则与实际表单；缺官网请用浏览器补查，不能凭期刊名通过'))
    return str(dest)

def seed_lookups(spec,refs):
    """Treat another revision's evidence as read-only, even on a cache miss."""
    folder=Path(spec['cache'])
    if not spec.get('seed_cache'):return
    folder.mkdir(exist_ok=True,parents=True)
    for ref in refs:
        name=f"{ref['id']:03}.json"
        source=Path(spec['seed_cache'])/name
        dest=folder/name
        if dest.exists() or source.is_symlink() or not source.is_file():continue
        try:
            data=source.read_bytes()
            item=json.loads(data)
            if item['ref']!=ref or not 0<=age(item['attempts'][0]['at'])<=7*86400:continue
            if not isinstance(item['candidates'],list):continue
        except (ValueError,IndexError,KeyError,TypeError,OSError):continue
        with dest.open('xb') as out:out.write(data)

def lookup(start):
    spec=start['v4']['publication']
    paper=spec['paper']
    F.verify(paper)
    path=Path(spec['ledger'])
    if path.exists():return str(path)
    if spec['count']:
        _,refs=A.records(A.extract(paper['path']))
    else:refs=[]
    folder=Path(spec['cache'])
    if not spec['offline'] and refs:
        seed_lookups(spec,refs)
        A.collect(paper['path'],folder)
    rows=[]
    for r in refs:
        source=folder/f"{r['id']:03}.json"
        item=C.load(source) if source.exists() and not spec['offline'] else None
        if item:need(item['ref']==r,'缓存与引文不符')
        options=item['candidates'] if item else []
        access=[]
        if item and not spec['offline']:
            public=[c for c in options if c['similarity']>=.75 and c.get('pdf') and c['pdf'].startswith('https://')]
            for link in list(dict.fromkeys(c['pdf'] for c in public))[:2]:
                access.append(A.public_text(link,folder/'source-text'))
        row=dict(access=access,id=r['id'],raw=r['raw'],lookup=F.ref(source) if item else None,
                 candidate_flags=[A.differences(r,c) for c in options],identity='unverified',
                 selected=None,metadata={},identity_note='',proof=[],claims=[
                     dict(**q,status='unverified',reason='',evidence=[]) for q in r['claims']])
        if spec.get('verification')=='4.6':
            row['edition_check']=dict(status='unverified',source_id='',reason='',record=None)
            if not spec['offline']:
                live=folder/f"{r['id']:03}.edition.json"
                if not live.exists():F.save_new(live,dict(raw=r['raw'],result=Q.metadata_status(r)))
                snapshot=C.load(live)
                need(snapshot['raw']==r['raw'],'撤更记录与当前文献不一致')
                row['live_metadata']=snapshot['result']
                row['edition_receipt']=F.ref(live)
            for claim in row['claims']:
                claim.update(comparison=Q.template(),support_anchor='')
        rows.append(row)
    gaps=A.coverage(A.extract(paper['path'])) if refs else {}
    extra=[]
    for doi in gaps.get('appendix_dois',[]):
        import repair
        attempts,metadata=repair.doi_record(doi) if not spec['offline'] else ([],None)
        extra.append(dict(doi=doi,attempts=attempts,metadata=metadata,status='unverified',evidence=[]))
    F.save_new(path,dict(paper=paper,rows=rows,coverage=gaps,appendix=extra))
    return str(path)

def evidence(item,whole=False):
    need(isinstance(item,dict),'证据必须为记录')
    link=urlsplit(item.get('url',''))
    need(link.scheme=='https' and link.hostname and not link.username,'证据须有公开来源')
    ref=item['file']
    F.verify(ref)
    body=Story.read(ref['path'])
    excerpt=item.get('quote','')
    need(isinstance(excerpt,str) and len(excerpt.strip())>=8 and Story.normalized(excerpt) in body,'证据原文无法定位')
    need(len(item.get('locator','').strip())>=2,'缺页码或小节')
    if whole:need(item.get('kind')=='fulltext','摘要、标题、引文列表不能替代原文')
    return link.hostname

def excerpt_conflicts(rows):
    """Reject identifiable excerpt indexes. Other formats still need independent reading."""
    conflicts=set()
    checked={}
    for row in rows:
        for claim in row['claims']:
            if claim['status']!='supported':continue
            for e in claim['evidence']:
                if e.get('kind')!='fulltext':continue
                path=Path(e['file']['path'])
                if path not in checked:
                    with path.open('rb') as f:head=f.read(65536).decode('utf8','ignore').strip()
                    marker=re.search(r'limited quotations only|short exact extract only|excerpts only|仅供定位的摘录|仅含短摘',head[:1024],re.I)
                    try:data=json.loads(head) if head.startswith('[') else None
                    except (ValueError,RecursionError):data=None
                    index=isinstance(data,list) and data and all(isinstance(t,list) and len(t)==4 and
                        isinstance(t[1],str) and t[1].startswith('https://') for t in data)
                    checked[path]=bool(marker or index)
                if checked[path]:conflicts.add(row['id'])
    return sorted(conflicts)

def repeated_support(rows):
    """Flag identical rationale AND passages for different claims, not shared sources."""
    problems=[]
    for row in rows:
        previous={}
        for claim in row['claims']:
            if claim['status']!='supported':continue
            passages=frozenset(Story.normalized(e['quote']) for e in claim['evidence'])
            key=(Story.normalized(claim['reason']),passages)
            if key in previous and Story.normalized(claim['text'])!=Story.normalized(previous[key]['text']):
                problems.append([row['id'],previous[key]['line'],claim['line']])
            else:previous[key]=claim
    return problems

def check_ledger(start,work):
    spec=start['v4']['publication']
    need(work.get('references')==spec['ledger'],'未采用本次逐条清单')
    paper=spec['paper']
    F.verify(paper)
    ledger=C.load(spec['ledger'])
    need(ledger['paper']==paper,'核查的是其他版本')
    refs=A.records(A.extract(paper['path']))[1] if spec['count'] else []
    rows=ledger['rows']
    need(len(rows)==len(refs)==spec['count'],'漏项或增删文献')
    blocked=[]
    for r,x in zip(refs,rows):
        need(x['id']==r['id'] and x['raw']==r['raw'],'条目身份不一致')
        if x.get('lookup'):
            F.verify(x['lookup'])
            item=C.load(x['lookup']['path'])
            need(item['ref']==r and item['attempts'],'未逐条查询或记录错配')
        else:item=None
        need(x['identity'] in ('verified','conflict','unverified'),'书目状态无效')
        need(len(x['identity_note'].strip())>=6,'逐条写清书目核查结果')
        for p in x['proof']:evidence(p)
        if x['identity']=='verified':
            need(item and not spec['offline'] and any(a.get('http')=='200' for a in item['attempts']),'没有在线核查凭证')
            m=x['metadata']
            need(all(m.get(k) for k in ['title','authors','year','publication']),'缺作者、题名、年份或载体')
            if x['selected'] is not None:
                idx=x['selected']
                need(type(idx)==int and 0<=idx<len(item['candidates']),'候选序号无效')
                c=item['candidates'][idx]
                need(all(c.get(k)==m.get(k) for k in ('title','year','authors','publication','doi')),'候选元数据已更换')
            else:need(x['proof'],'人工选定需绑定在线权威记录')
            flags=A.differences(r,m)
            need(not (set(flags)&{'title','authors','doi'}),'题名、作者或 DOI 实质冲突，先核实并修订')
            need(not (set(flags)&{'year','venue'}) or
                 (x['proof'] and x.get('equivalence') and len(x['equivalence'])>=20 and 'doi' not in flags),'字段冲突未解决')
            need(m.get('doi') or (x['proof'] and m.get('identifier') and x.get('no_doi_basis')),'无 DOI 时应核对版本和馆藏标识')
            need(x.get('author_order_checked') is True,'需人工核实作者顺序及缩写')
        need(len(x['claims'])==len(r['claims']),'正文引文漏核')
        good=bool(r['claims']) and x['identity']=='verified'
        for claim,orig in zip(x['claims'],r['claims']):
            need(all(claim.get(k)==orig.get(k) for k in ('text','line','column')),'引用句或位置已更改')
            need(claim['status'] in ('supported','partial','unsupported','unverified','misattributed'),'支持状态无效')
            need(len(claim['reason'].strip())>=8,'逐处说明证据范围')
            for e in claim['evidence']:evidence(e,claim['status']=='supported')
            if claim['status']=='supported':
                need(all(Path(e['file']['path']).resolve()!=Path(paper['path']).resolve() for e in claim['evidence']),'不能用稿件自证')
                need(claim['evidence'] and x['identity']=='verified','无直接全文支持')
                need(all(e.get('reference_id')==r['id'] and e.get('source_id')==(x['metadata'].get('doi') or x['metadata'].get('identifier')) for e in claim['evidence']),'全文来源与文献不一致')
            else:good=False
        if not good:blocked.append(r['id'])
    if spec.get('claim_policy')=='per_statement':
        conflicts=repeated_support(rows)
        need(not conflicts,'不同主张整组复用同一理由与原文，逐句核实 [文献,行,行] '+str(conflicts))
    if spec.get('source_scope')=='check_excerpts':
        blocked=sorted(set(blocked)|set(excerpt_conflicts(rows)))
    coverage=A.coverage(A.extract(paper['path'])) if refs else {}
    gaps=[]
    for name in ('missing','ambiguous','uncited'):
        gaps.extend(name+':'+str(i) for i in coverage.get(name,[]))
    extra=ledger.get('appendix',[])
    need([x['doi'] for x in extra]==coverage.get('appendix_dois',[]),'附录标识符缺失或变更')
    for item in extra:
        if item.get('status')!='verified':
            gaps.append('appendix:'+item['doi'])
            continue
        need(any(x.get('http')=='200' for x in item['attempts']) and item.get('metadata') and
             item['metadata']['doi'].casefold()==item['doi'].casefold() and item['evidence'],'附录缺原件、版本或来源')
        for e in item['evidence']:evidence(e)
    additional={}
    if spec.get('verification')=='4.6':
        for x in rows:
            if not spec['offline']:
                live=Path(spec['cache'])/f"{x['id']:03}.edition.json"
                need(x.get('edition_receipt')==F.ref(live) and C.load(live)==dict(raw=x['raw'],result=x.get('live_metadata')),'撤更回执缺失或改变')
        review=Q.evaluate(rows,evidence)
        blocked=sorted(set(blocked)|{i['id'] for i in review})
        additional=dict(verification='4.6',semantic_gaps=review)
    return dict(paper=paper,ledger=F.ref(spec['ledger']),count=len(rows),blocked=blocked,gaps=gaps,**additional,
                clear=bool(rows) and not gaps and not blocked and not spec['offline'])

def venue(v,submit):
    need(v.get('verdict') in ('verified','unverified','ineligible'),'栏目状态无效')
    for p in v.get('rules',[]):evidence(p)
    if v['verdict']!='verified':return False
    need(all(v.get(k) for k in ('journal','article_type','section','scope_fit','route','eligibility','rules','collection')),'缺期刊、栏目、类型或适用条件')
    need(v['route'] in ('regular','special'),'常规与特刊未区分')
    for r in v['rules']:
        need(r.get('official') is True and 0<=age(r['at'])<=7*86400,'官方规则须重新核实')
    if v['route']=='special':
        need(v['collection']!='none' and v['deadline'] and v['author_evidence'],'特刊缺资格证明或截止日期')
        need(age(v['deadline'])<=0,'已截止')
        for a in v['author_evidence']:F.verify(a)
    else:need(v['collection']=='none','常规稿仍选了专刊')
    links=' '.join(r['quote'] for r in v['rules'])
    need(v['article_type'].casefold() in links.casefold(),'官网摘录未对应文章类型')
    if v['route']=='special':
        need(v['collection'].casefold() in links.casefold(),'官网摘录与专刊不一致')
        need(v.get('conditions') and all(x.get('met') is True and x.get('evidence') in v['author_evidence'] for x in v['conditions']),'邀请、会议录用或其他限制未逐项验证')
    if submit:
        f=v.get('form')
        need(f and 0<=age(f['at'])<=86400,'缺当前投稿表单回读')
        F.verify(f['file'])
        need(all(f.get(k)==v[k] for k in ('journal','article_type','section','collection','route')),'表单与拟投栏目不一致')
        body=Story.read(f['file']['path'])
        need(all(t in body for t in [f['journal'],f['section'],f['article_type'],f['collection']]),'表单原文缺选中值')
        need(f.get('selection_confirmed') is True,'必须读取当前选中项，不能用下拉菜单选项列表')

    return True

def verify(start,work):
    spec=start['v4'].get('publication')
    if not spec:return None
    F.verify(spec['guide'])
    k=start['capability']
    if k in (REVIEW,CITE):
        result=check_ledger(start,work)
        if k==REVIEW and work['story']['verdict']=='pass':need(result['clear'],'引文未核清，须退修')
        return result
    v=work['venue']
    ok=venue(v,k==PACKAGE)
    if ok:
        if spec.get('verification')=='4.6':
            gaps=Q.venue_gaps(v)
            need(not gaps,'官网核验未覆盖本次栏目、费用、AI 或资格要求 '+str(gaps))
        need(not spec['offline'],'离线审查不能签发栏目通过')
        need('.' in v.get('publisher_domain','') and all(urlsplit(r['url']).hostname==v['publisher_domain'] or
             urlsplit(r['url']).hostname.endswith('.'+v['publisher_domain']) for r in v['rules']),'核对出版社官方域名')

    if k==PACKAGE:
        need(ok,'投稿表单或资格未核实')
        import panel
        need(work.get('panel_root'),'缺少终稿六席独立审查')
        panel.verify_submission(Path(work['panel_root']),Path(spec['paper']['path']))
        target=C.load(Path(work['panel_root'])/'editor/input/venue.json')
        need(Q.same_target(target,v,spec.get('verification')=='4.6'),'期刊、稿型、栏目或特刊路径有变或缺证，需重审')
        need(v.get('ai_policy')=='compliant' and v.get('ai_evidence'),'AI 使用适格性未核查')
        evidence(v['ai_evidence'])
        ref=work.get('citation_receipt')
        need(ref,'缺终稿引用凭证')
        p=Path(ref)
        fin=C.load(p)
        prev=C.load(p.with_name('begin.json'))
        need(prev['capability']==CITE and prev.get('purpose')=='formal','缺正式终稿引文审计')
        F.check(C.load(C.index_path()),prev,fin)
        result=fin['publication']
        need(result['clear'] and result['paper']['sha256']==spec['paper']['sha256'],'终稿版本或引用核验不符')
        F.verify(result['paper'])
        F.verify(result['ledger'])
        rows=C.load(result['ledger']['path'])['rows']
        if spec.get('verification')=='4.6':
            need(result.get('verification')=='4.6' and not Q.evaluate(rows,evidence),'缺当前版本的语义、撤更或引文依据')
        need(not excerpt_conflicts(rows),'存在以局部摘录充当全文的记录，需重新核对')
        need(not repeated_support(rows),'不同论断需分开核对证据')
        for row in rows:
            need(any(a.get('http')=='200' and 0<=age(a['at'])<=7*86400 for a in C.load(row['lookup']['path'])['attempts']),'投稿前需刷新过期书目记录')
    decision=dict(clear=ok,route=v.get('route'),journal=v.get('journal'))
    if start.get('v4',{}).get('venue_scope'):
        decision.update(scope='submission' if k==PACKAGE else 'public_rules_only',
                        submission_approved=False,form_verified=bool(ok and k==PACKAGE))
    return decision
