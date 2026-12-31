"""Review evidence. Read only, local only. A round verdict is never submission authority."""
import hashlib
import json
import re
import unicodedata
import zipfile
from xml.etree.ElementTree import ParseError
from pathlib import Path

import independent as I
import phase_control as P
import source_audit as A

MARK = re.compile(r'[【\[]\s*(重大|一般|建议)\s*[】\]]')
VENUE = re.compile(r'投稿|编辑部|许可|费用|归档|特刊|栏目|期刊|声明|版权|授权|仓储|存储|出版|投稿系统|deposition|archive|repository|license|permissions',re.I)
SIGN = re.compile(r'^核销\s+([a-zA-Z0-9_-]+)\s*\|\s*(fixed|rebutted|open)\s*\|\s*(.+)$')
SCIENCE_PROTOCOL = (
    ' 无论首行判决如何，作者本人核验、签署或许可与可独立检查的学术问题分行。'
    '仅整稿盲审或终稿复审才另列学术整稿结论，定向复审不要写该栏。'
    '实测并单列“全稿复核 | 实际Word的64位小写SHA256”，仅写一次。'
    '报告末行写“学术整稿判定 | PASS 或 REVISE 或 BLOCKED | 本席同版证据及理由”，只选一个英文词。'
    '无法验证的科学问题、影响研究合法性或数据可用性的缺口不得给学术通过。')
PROTOCOL = (' 逐条写清该问题影响科学结论、投稿资格还是两者，须由作者本人确认的项目写“作者确认”。'
            '仅在可以无保留通过时给 PASS。定向复审时，逐个引用 followup.json 中给出的原 ID，另起一行写'
            '“核销 ID | fixed 或 rebutted 或 open（只选一个英文词） | 在本轮材料的独立核验位置及结果”。'
            '不可把建议升级为重大，不把未派意见视为已解决。新增问题另列。'
            '请将指南和正文的实际阅读与目录检查分成不同命令，确保每项都有可核对内容，不能只列路径。'
            '复现席如可安全重算，报告实际执行输出的至少两个原样数值及至少一个实测反例或负对照，并给出可定位命令。') + SCIENCE_PROTOCOL


def academic_vote(body, word):
    '''Report a reviewer's explicit scope only, never infer from the formal verdict.'''
    lines = body.strip().splitlines()
    if not lines or not word or not re.fullmatch(r'[0-9a-f]{64}', word):
        return 'unknown'
    if body.count('学术整稿判定') != 1 or not re.search(r'(?<![a-fA-F0-9])' + word + r'(?![a-fA-F0-9])', body):
        return 'unknown'
    attestations = [line.strip().strip('*') for line in lines if '全稿复核' in line and '|' in line]
    if attestations and attestations != ['全稿复核 | ' + word]:
        return 'unknown'
    # Earlier reports can end with separate submission and author conditions.
    # Do not search for a favorable label in the narrative or ignore other text.
    lines=[line.strip() for line in lines if line.strip()]
    if lines and re.fullmatch(r'本人声明条件\s*\|\s*作者确认\s*\|\s*[^|\s][^|]*',lines[-1]):
        lines.pop()
    if lines and re.fullmatch(r'投稿资格\s*\|\s*(?:PASS|REVISE|BLOCKED)\s*\|\s*[^|\s][^|]*',lines[-1]):
        lines.pop()
    if not lines:
        return 'unknown'
    line = lines[-1]
    if line.startswith('**') and line.count('**') == 2:
        line = line.replace('**', '')
    match = re.fullmatch(r'学术整稿判定\s*\|\s*(PASS|REVISE|BLOCKED)\s*\|\s*([^|]+)', line)
    if not match or not match[2].strip() or re.search(r'\b(PASS|BLOCKED|REVISE)\b',match[2]):
        return 'unknown'
    return match[1]


def conflicting_vote(body,word):
    # Legacy reports without this field remain subject to the original requirements.
    if re.search(r'(?m)^\s*投稿资格\s*\|\s*(?:REVISE|BLOCKED)\s*\|',body):
        return True
    return '学术整稿判定' in body and academic_vote(body,word)!='PASS'


def current_findings(seats):
    '''Separate the latest report from the cumulative unresolved ledger.'''
    rows = tasks(seats)
    return dict(actionable=[r['id'] for r in actionable(rows)],
                author_only=[r['id'] for r in rows if r['mandatory'] and human_only(r)],
                suggestions=[r['id'] for r in rows if not r['mandatory']])



def parse_report(role,seat):
    """Stable keys point to immutable reviewer evidence. System work is kept separate."""
    content=Path(seat['report']).read_text().splitlines()
    result=[]
    for lineno,line in enumerate(content,1):
        match=MARK.search(line)
        if not match:
            continue
        priority=match.group(1)
        author=bool(_PERSONAL.search(line))
        venue=bool(VENUE.search(line))
        block=priority!='建议'
        result.append(dict(id=f"{role}-{seat['digest'][:20]}-{lineno}", role=role,
                           report_sha=seat['digest'],line=lineno,issue=line,
                           origin='reviewer',severity=priority,mandatory=block,
                           owner='author' if author else 'workflow',
                           author_confirmation=author,venue_check=venue,
                           affects_science=bool(role!='editor' or not (author or venue) or
                                                re.search(r'样本|结论|结果|效应|计算|对照|实证|适用范围',line)),
                           blocks_submission=block,status='open' if block else 'suggestion'))
    return result


def tasks(seats):
    """Clarification is a dispatch instruction, never an invented major review finding."""
    rows=[]
    for role,seat in seats.items():
        issues=parse_report(role,seat)
        rows.extend(issues)
        if seat['verdict']!='PASS' and not any(x['mandatory'] for x in issues):
            rows.append(dict(id=f"clarify-{role}-{seat['digest'][:20]}",role=role,report_sha=seat['digest'],
                             issue='判决未通过但没有明确的必改条目，须请原角色明确范围和依据',
                             mandatory=True,origin='system',severity=None,status='clarification',
                             blocks_submission=True,author_confirmation=False))
    return rows


def affected(before,after):
    """Changes to the paper of unknown semantic scope require a full review."""
    import panel
    changed={k for k in set(before)|set(after) if before.get(k)!=after.get(k)}
    roles=set()
    for name in changed:
        if name=='venue.json':
            roles.add('editor')
        elif name.startswith('sources/'):
            roles.add('citations')
        elif name.startswith(('code/','data/','figures/','tables/')):
            roles.update(('replication','methods','field','critic'))
        else:
            roles.update(panel.SEATS)
    return sorted(roles)


def _normal(s):
    return re.sub(r'[\W_]+','',unicodedata.normalize('NFKC',s).casefold())


def _hit(text,output):
    # Keep offsets in normalized text. Short fixtures have to match in full.
    width=min(len(text),48)
    if not width or len(output)<width:
        return None
    for pos in range(0,len(output)-width+1,max(1,width//3)):
        fragment=output[pos:pos+width]
        at=text.find(fragment)
        if at>=0:
            return dict(source_offset=at,output_offset=pos,length=width,
                        segment_sha256=hashlib.sha256(fragment.encode()).hexdigest())
    return None


def _materials(root,role,receipt):
    address=Path(receipt['report']).parent/'request.txt' if receipt else None
    if address and address.is_file():
        raw=address.read_text()
        match=re.search(r'专业入口 (.+?) 的相关部分',raw)
        if match:
            # A logged request must not direct file inspection to an arbitrary host file.
            guide=Path(match.group(1)).resolve()
            if guide.is_relative_to((Path.home()/'.codex/academic-research-source-cache').resolve()):
                yield 'guide',guide
    for base in ((root/role,) if (root/role/'input').is_dir() else (root,)):
        if not receipt or not address or not address.exists():
            yield 'guide',base/'SKILL.md'
        for ext in ('txt','md','docx'):
            yield 'paper',base/'input'/('paper.'+ext)


def program_call(command,programs):
    # Codex wraps commands in a login shell. A path in ls, echo or wc arguments is not execution.
    body=re.sub(r"""^(?:\S*/)?(?:[bz]a?sh|zsh|sh)\s+-\w*c\s+['"]?""",'',command)
    pattern=r'(?:^|[;&|\n(])\s*(?:[.\w/+-]+=\S+\s+)*(?:[\w.~/+-]*/)?(?:'+programs+r')(?=\s|$|[;&|])'
    return re.search(pattern,body) is not None


def _numbers(output):
    return set(re.findall(r'(?<![\w.])-?\d+(?:\.\d+)?(?:e[-+]?\d+)?(?!\w)',output,re.I))


def replication_supported(trace,src=None,seat=None):
    # Only a declared non-numeric study may use source reconstruction. Numeric and
    # mixed designs always retain the execution and counterexample requirement.
    if src and seat and (src/'venue.json').is_file() and P.load(src/'venue.json').get('study_kind')=='qualitative':
        return verify_sources(src,seat)
    return any(x.get('reported_values',0)>=2 and x.get('counterexample_reported')
               for x in trace.get('recalculation_evidence',[]))


def read_evidence(root,role,receipt,commands):
    """Match returned text, even when a later shell subcommand failed. Do not store it."""
    evidence={'guide':[],'paper':[],'recalculation':[]}
    materials={'guide':[],'paper':[]}
    for kind,p in _materials(root,role,receipt):
        if not p.is_file() or p.is_symlink() or p.stat().st_size>64*1024**2:
            continue
        try:
            text=_normal(A.extract(p))
        except (ValueError,OSError,UnicodeError,KeyError,zipfile.BadZipFile,ParseError):
            continue
        if text:
            materials[kind].append((text,p,I.sha(p)))
    report=Path(receipt['report']).read_text() if receipt and role=='replication' else ''
    interpreters=r'python[0-9.]*|Rscript|julia|node|octave|matlab|java|bash|sh'
    readers=r'cat|head|tail|less|more|sed|awk|rg|grep|bat|nl|pdftotext|textutil|unzip|perl|ruby|read|cut|strings|pandoc|od|dd'
    for number,c in commands:
        command=c.get('command','')
        output=c.get('aggregated_output','')
        if not isinstance(output,str) or not output.strip():
            continue
        # Listing, path echoes, tests for existence, and --help alone are not reads.
        run=program_call(command,interpreters)
        if not run and not program_call(command,readers):
            continue
        line=dict(id=c.get('id'),log_line=number,exit_code=c.get('exit_code'))
        normalized=_normal(output)
        for kind,sources in materials.items():
            for text,path,digest in sources:
                result=_hit(text,normalized)
                if result:
                    evidence[kind].append(dict(**line,path=str(path),sha256=digest,**result))
                    break
        if role=='replication' and c.get('exit_code')==0 and run:
            nums=_numbers(output)
            if len(nums)>=2 and re.search(r'\b(sum|mean|median|repro\w*|check\w*|verif\w*|assert|audit\w*|replic\w*|bootstrap\w*|test\w*|calculat\w*|run\w*)\b|[.]py\b|[.]R\b',command,re.I):
                evidence['recalculation'].append(dict(**line,output_sha256=hashlib.sha256(output.encode()).hexdigest(),
                                                      numeric_values=len(nums),reported_values=len(nums & _numbers(report)),
                                                      counterexample_reported=bool(re.search(
                                                          r'反例|负对照|不可行|counterexample|negative control',report,re.I))))
    return evidence


def _assignments(rows):
    if isinstance(rows,str):
        yield dict(issue=rows)
    elif isinstance(rows,list):
        for row in rows:
            yield from _assignments(row)
    elif isinstance(rows,dict):
        if 'prior' in rows:
            yield from _assignments(rows['prior'])
        if 'issue' in rows or 'original' in rows or 'id' in rows:
            yield rows


def _find(ledger,role,a):
    """Legacy labels are not unique. Only an exact, unambiguous origin is attributable."""
    candidates=[]
    text=a.get('issue') or a.get('original')
    for item in ledger.values():
        if item['role']!=role or (a.get('report_sha') and a['report_sha']!=item['report_sha']):
            continue
        if a.get('id')==item['id'] and (not text or text==item['issue']):
            return item
        if text and isinstance(text,str) and text.strip()==item['issue'].strip():
            candidates.append(item)
    return candidates[0] if len(candidates)==1 else None


def _signoffs(seat):
    values={}
    for lineno,line in enumerate(Path(seat['report']).read_text().splitlines(),1):
        m=SIGN.fullmatch(line.strip())
        if m:
            ident,status,detail=m.groups()
            I.require(ident not in values,'重复核销同一审稿意见')
            values[ident]=dict(status=status,line=lineno,report_sha=seat['digest'],thread=seat['thread'],
                               detail_sha256=hashlib.sha256(detail.encode()).hexdigest(),
                               substantive=len(detail.strip())>=8)
    return values


def update_ledger(ledger, seats, assignments, snapshot, round_id, trace=None):
    """Never infer closure from a per-seat verdict or a reply from the manuscript author."""
    for old in ledger.values():
        closed=old.get('closed_by')
        if closed and any(snapshot.get(name)!=value for name,value in closed['evidence'].items()):
            old['status']='reopened'
            old.pop('closed_by')
    for role,seat in seats.items():
        signed=_signoffs(seat)
        for entry in _assignments(assignments.get(role,[])):
            old=_find(ledger,role,entry)
            if not old:
                continue
            answer=entry.get('response',entry.get('action_and_evidence',entry.get('resolution',entry.get('action'))))
            receipt=dict(round=round_id,role=role,thread=seat['thread'],verdict=seat['verdict'],
                         response_sha256=hashlib.sha256(json.dumps(answer,sort_keys=True).encode()).hexdigest() if answer else None)
            old.setdefault('followups',[]).append(receipt)
            if old['id'] not in signed:
                if old['status']=='open' and old['mandatory']:
                    old['status']='assigned_unverified'
                continue
            check=signed[old['id']]
            receipt['review']=check
            change=answer if isinstance(answer,dict) else {}
            material=change.get('proof') or {}
            verified=bool(material) and isinstance(material,dict) and all(
                digest and snapshot.get(name)==digest for name,digest in material.items())
            receipt['evidence']=material
            read=trace and trace.get(role,{})
            if (check['status'] in ('fixed','rebutted') and check['substantive'] and
                    entry.get('id')==old['id'] and entry.get('report_sha')==old['report_sha'] and
                    check['status']==change.get('status') and verified and
                    read and read.get('state')=='completed' and read.get('inspection_required') is False):
                old.update(status='awaiting_author' if old.get('author_confirmation') else check['status'],closed_by=receipt)
            elif check['status']=='open':
                old.update(status='open')
                old.pop('closed_by',None)
    for row in tasks(seats):
        row.update(round=round_id)
        key=row['id']
        if key in ledger:
            ledger[key].setdefault('recurrences',[]).append(round_id)
            if row['mandatory']:
                ledger[key]['status']=row['status']
                ledger[key].pop('closed_by',None)
        else:
            ledger[key]=row
    return [x for x in ledger.values() if x['mandatory'] and x['status'] not in ('fixed','rebutted')]


def summarize(roots,paper):
    """Validate each supplied chain, in order. No writes, dispatch, or network."""
    import panel,supervision
    paths=[Path(p).resolve() for p in roots]
    I.require(paths and len(paths)==len(set(paths)),'需要不同的冻结审稿轮次')
    seals=[P.load(p/'frozen.json') for p in paths]
    start=0
    for i,path in enumerate(paths):
        if i+1==len(paths) or seals[i+1]['first_round']:
            chain=panel.review_chain(path)
            I.require(chain['rounds']==list(map(str,reversed(paths[start:i+1]))),'审稿链次序不完整')
            start=i+1
    ledger={}
    rounds=[]
    valid={}
    seen=set()
    problems=[]
    previous={}
    invalidated={}
    latest={}
    for i,(p,f) in enumerate(zip(paths,seals),1):
        snapshot=P.load(p/'snapshot.json')
        seats=f['seats']
        I.require(not seen.intersection(s['thread'] for s in seats.values()),'审稿线程重复')
        seen.update(s['thread'] for s in seats.values())
        assignments={} if f['first_round'] else P.load(p/'assignments.json')
        changes=affected(previous,snapshot) if previous else []
        for role in changes:
            if role in valid:
                invalidated[role]=dict(**valid.pop(role),reason='受审材料变化')
        results={}
        traces={}
        for role,seat in seats.items():
            t=supervision.trace_status(p,role,seat)
            traces[role]=t
            info=dict(round=i,thread=seat['thread'],verdict=seat['verdict'],report_sha=seat['digest'],
                      report=seat['report'],log=seat['log'],trace=t)
            results[role]=info
            if t['state']!='completed' or t['inspection_required']:
                problems.append(f'{i}/{role} 读源或读稿证据不足')
            if t['state']=='completed' and seat['verdict']=='PASS' and not t['inspection_required']:
                valid[role]=dict(round=i,thread=seat['thread'],snapshot=f['inputs'],reason_code='unaffected')
                invalidated.pop(role,None)
            else:
                valid.pop(role,None)
        pending=update_ledger(ledger,seats,assignments,snapshot,i,traces)
        passed=sum(s['verdict']=='PASS' for s in seats.values())
        latest=dict(passed=passed,assigned=len(seats),round_clear=passed==len(seats),
                    unassigned=sorted(set(panel.SEATS)-set(seats)),roles={r:s['verdict'] for r,s in seats.items()})
        pair=supervision.paired_text(p/'editor/input')
        if pair=='different':
            problems.append(f'{i} 受审文本和 Word 不一致')
        rounds.append(dict(**latest,index=i,root=str(p),seats=results,first_round=f['first_round'],
                           snapshot=f['inputs'],word=snapshot.get('paper.docx'),text_match=pair,
                           affected=changes,unresolved_ids=[x['id'] for x in pending]))
        previous=snapshot
    paper=Path(paper)
    digest=I.sha(paper)
    matches=previous.get('paper.'+paper.suffix.lower().lstrip('.'))==digest
    if not matches:
        problems.append('交付稿与末次送审稿不同，须重评差异')
        for role,item in valid.items():
            invalidated[role]=dict(**item,reason='交付稿另改')
        valid={}
    final_scope=not seals[-1]['first_round'] and panel.final_scope(assignments,previous)
    whole=bool(seals[-1]['first_round'] or final_scope)
    six=bool(whole and matches and latest['round_clear'] and not latest['unassigned'])
    academic_only=bool(next(seal.get('academic_only',False) for seal in reversed(seals) if seal['first_round']) or
                       (final_scope and panel.academic_scope(assignments)))
    latest['current_findings']=current_findings(seats)
    latest['academic_only']=academic_only
    evidence_problems=list(problems)
    if not whole:
        problems.append('本轮仅核销指定问题，未核验整稿')
    if final_scope and not all(panel.attested(seat,previous) for seat in seats.values()):
        six=False
        problems.append('末轮缺同版全稿复核签回')
    if seals[-1]['first_round'] and not seals[-1].get('clear'):
        problems.append('首审未放行')
    replication=rounds[-1]['seats'].get('replication',{}).get('trace',{})
    if (whole and matches and not latest['unassigned'] and not evidence_problems
            and (not final_scope or all(panel.attested(s,previous) for s in seats.values()))):
        latest['academic_votes']={role:academic_vote(Path(s['report']).read_text(),previous.get('paper.docx'))
                                  for role,s in seats.items()}
    if whole and any(s['verdict']=='PASS' and conflicting_vote(Path(s['report']).read_text(),previous.get('paper.docx'))
                     for s in seats.values()):
        six=False
        problems.append('首行通过与学术整稿判定不一致，须核对原报告')
    if academic_only:
        six=False
        problems.append('本轮仅限学术整稿审查，不能作为正式终稿放行')
    if six and not replication_supported(replication,paths[-1]/'replication/input',seats['replication']):
        problems.append('缺独立复算或非数值来源重建与反例凭据')
    issues=[v for v in ledger.values() if v['origin']=='reviewer']
    decisions={k:[row['id'] for row in ledger.values() if row['status']==k]
               for k in sorted({row['status'] for row in ledger.values()})}
    return dict(adjudication=decisions,rounds=rounds,latest=latest,evidence_problems=evidence_problems,current_paper_match=matches,paper_sha=digest,
                six_current_pass=six,whole_manuscript=whole,review_ready=bool(six and not pending and not problems),
                issues=issues,clarifications=[v for v in ledger.values() if v['origin']=='system'],
                unresolved=pending,unverified_ids=[x['id'] for x in pending if x.get('followups') and
                    not any('review' in receipt for receipt in x['followups'])],
                pending_scope='历史未逐项独立核销项也计入，不等同实际未改缺陷',
                author_items=[v for v in pending if v['author_confirmation']],
                carried={k:v for k,v in valid.items() if k not in latest['roles']},
                invalidated=invalidated,problems=problems,publication_authorized=False)

# Author evidence remains mandatory, but a model cannot produce it by rereviewing.
_PERSONAL=re.compile(r'作者本人|作者确认|作者资格|作者责任|作者贡献|作者声明|署名|利益冲突|作者批准|全体作者|本人签|真实贡献|人工复核声明|人类(?:贡献|监督)|经费声明|基金声明|作者签字|\bauthorship\b|author (?:approval|contributions?)|competing interests|funding declaration|(?-i:\bCRediT\b)',re.I)
_ACTION=re.compile(r'补做|补算|重算|缺少对照|修改(?:图|表|正文)|补实验|实验设计|分母错误|原文不支持|统计显著|未见动作|抽样偏差|数据泄漏|代码错误|无法复现|对照组|效应方向|置信区间|重新估计|样本重叠|数据偏差|结论夸大|缺失值|研究方法|文献错误|修改引文|\b(?:recalculat|reanalys|confound|bias|misquot|replicat)\w*|[0-9]%',re.I)

_MIXED=re.compile(
    r'更正(?:图|表|正文|数据|数值|引文)|(?:样本量|正文|图表|引文|原文|引用|分母|数值|统计量).{0,26}(?:不一致|矛盾|相反|不符|错误|错配)|'
    r'(?:缺少|缺失|未取得|未经|无必要的)(?:必要的)?伦理(?:审查|审批|批准)|(?:原始|个人|受限)数据(?:使用)?(?:未经授权|使用违规)|'
    r'(?:unapproved use|unauthori[sz]ed use|inconsistent sample|contradicts? the source|missing ethics approval)',re.I)

def human_only(row):
    if not isinstance(row,dict):return False
    if row.get('status')=='awaiting_author':return True
    line=str(row.get('issue') or row.get('original') or '')
    return bool(_PERSONAL.search(line) and not _ACTION.search(line) and not _MIXED.search(line))

def actionable(rows):
    return [x for x in rows if x.get('mandatory') and not human_only(x)
            and x.get('status') not in ('fixed','rebutted','suggestion')]

def has_work(items):
    entries=list(_assignments(items))
    if not entries:return False
    for x in entries:
        response=x.get('response') or {}
        if isinstance(response,dict) and response.get('status')=='open':continue
        if not human_only(x) and x.get('mandatory') is not False:return True
    return False


def verify_sources(src,seat):
    """Verify two distinct primary passages, including a rival or disconfirming case."""
    report=Path(seat['report']).read_text()
    reads=[]
    with Path(seat['log']).open() as stream:
        for line in stream:
            if not line.strip().startswith('{'):continue
            event=json.loads(line)
            item=event.get('item') or {}
            if (event.get('type')=='item.completed' and item.get('type')=='command_execution'
                    and item.get('exit_code')==0 and program_call(item.get('command',''),r'cat|sed|head|tail|rg|grep|python[0-9.]*|pdftotext')):
                reads.append(item.get('aggregated_output',''))
    seen=set()
    for kind in ('依据','反例'):
        hits=re.findall('^'+kind+r' *[|] *([^|\n]+) *[|] *([^|\n]+) *[|] *([^|\n]+)$',report,re.M)
        if not hits:return False
        path,quote,reason=[part.strip() for part in hits[0]]
        file=(src/path).resolve()
        if not (file.is_relative_to(src.resolve()) and path.startswith(('sources/','data/','support/'))
                and '..' not in Path(path).parts and file.suffix.lower() in ('.txt','.md','.docx','.csv','.json','.tsv') and file.is_file() and file.stat().st_size<=64*1024**2
                and len(quote)>=12 and quote not in seen and len(reason)>=8 and quote in A.extract(file)
                and any(quote in output for output in reads)):return False
        seen.add(quote)
    return len(seen)==2
