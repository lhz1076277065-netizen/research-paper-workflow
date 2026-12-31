"""An explicitly authorized independent panel on a changed Word, within one project.

A fresh blind report cannot adjudicate earlier findings or clear submission.
Keep the authorization and predecessor index outside the isolated inputs.
"""
import hashlib
import json
from pathlib import Path
import re

import continuity47 as C
import independent as I
from independent import require
import panel
import phase_control as P
import review46 as R
from seat_recovery import halted


def check_scope(quote,additional):
    """Require a direct, affirmative instruction. The coordinator checks context too."""
    require(isinstance(quote,str) and type(additional) is int and additional>0,'须有明确授权和正整数次数')
    text=quote.casefold().strip()
    require(re.search(r'盲审|blind (?:review|panel)',text)
            and re.search(r'授权|同意|允许|请|authorize|approve|please',text)
            and re.search(r'追加|额外|突破|增加|继续|additional|another|extend',text)
            and not re.search(r'禁止|拒绝|撤销|不得|暂停|[没未不]有?\s*(?:再|予|会|能|可|要|准|同意|允许|授权|追加|继续|进行|盲审)|[?？]|\b(?:no|never|not|deny|denied|stop)\b|n.t\b',
                              re.sub(r'(?:暂时?|先)?不要投稿|do not submit\b','',text)),
            '须有明确追加独立盲审的原始授权')
    numbers={'一':1,'二':2,'两':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9,'十':10,
             'another':1,'one':1,'two':2,'three':3,'four':4,'five':5}
    limits=re.findall(r'(?<!第)(\d+|[一二两三四五六七八九十]+)\s*(?:次|轮)(?!序)|\b(another|one|two|three|four|five|\d+)\s+(?=(?:additional |more )?(?:blind |round|panel|review))',text)
    caps=[int(n) if n.isdecimal() else numbers.get(n,0) for a,b in limits if (n:=a or b)]
    if caps:
        require(additional<=min(caps),'不得超过原文的授权次数')
    else:
        require(additional==1 or re.search(r'直[至到].{0,20}通过|until .{0,24}pass',text),'未明确连续授权时仅可追加一轮')


def plan(scope,parent,out,src,request):
    require(not halted(scope),'项目已暂停或超时')
    require(panel._scope(parent)==scope==panel._scope(out) and out.is_relative_to(scope)
            and out!=scope and not out.is_relative_to(src) and not src.is_relative_to(out),
            '须在同一原项目内使用独立的盲审目录')
    book=scope/'.rpw-review-budget.json'
    require(book.is_file() and not book.is_symlink(),'缺原项目审稿记录')
    records=panel.budget_records(scope)
    current=records.pop(str(out),None)
    require(str(parent) in records and records[str(parent)]['kind']=='full','须关联最近已封存盲审')
    require(current is not None or not out.exists() or not any(out.iterdir()),'不能复用无本次预扣记录的非空目录')
    require(request['project']==C.identity(scope),'授权与项目不符')
    quote=request['quote']
    check_scope(quote,request['additional'])
    source=C.local(scope,request['source'])
    require(not source.resolve().is_relative_to(src) and source.stat().st_size<=8*1024**2,
            '授权必须留在项目私有区')
    require(source.read_text().strip()==quote.strip(),'须引用完整的原始授权消息')
    grant=dict(project=request['project'],parent=str(parent),parent_sha256=request['parent_sha256'],
               source=request['source'],sha256=request['sha256'],offset=source.read_text().find(quote),
               length=len(quote),quote_sha256=C.digest(quote),additional=request['additional'])
    C.check_grant(scope,grant)
    require(isinstance(request['reason'],str) and len(request['reason'].strip())>=8,
            '须说明实质修订及对应证据')
    snapshot=panel.validate_snapshot(src)
    word=snapshot.get('paper.docx')
    require(word and word==request['word_sha256'],
            '新版 Word 或材料不符')
    history={}
    previous=[]
    used=0
    for name,entry in records.items():
        directory=Path(name)
        require(not out.is_relative_to(directory) and not directory.is_relative_to(out)
                and (directory/'frozen.json').is_file(),'原轮未完成或目录重叠')
        seal=P.load(directory/'frozen.json')
        require(seal['inputs']==I.sha(directory/'snapshot.json') and
                P.load(directory/'snapshot.json').get('paper.docx')!=word,
                '历史指纹变化或本版已经受审')
        history[name]=I.sha(directory/'frozen.json')
        previous.append((name,max(seat['ended'] for seat in seal['seats'].values())))
        old=entry.get('blind_revision')
        if old and (old['quote_sha256']==grant['quote_sha256'] or old['sha256']==grant['sha256']):
            require(old['additional']==grant['additional'],'同一授权不得扩大次数')
            used+=1
    require(used<grant['additional'],'本次授权的盲审次数已用完')
    require(max(previous,key=lambda row:row[1])[0]==str(parent),'只能接续最近封存的盲审')
    prior=panel.sealed(parent,parent/'editor/input')
    require(set(prior['seats'])==set(panel.SEATS),'前轮须有六席')
    actionable=R.actionable(R.tasks(prior['seats']))
    require(any(x.get('origin')=='reviewer' and x.get('affects_science') and
                R.academic_vote(Path(prior['seats'][x['role']]['report']).read_text(),
                                P.load(parent/'snapshot.json')['paper.docx'])!='PASS' for x in actionable),
            '无可独立复核的实质问题，不再启动整轮盲审')
    grant.update(word=word,reason_sha256=C.digest(request['reason']),history=history,
                 used=used+1,academic_only=True)
    proof=hashlib.sha256(json.dumps([snapshot,None],sort_keys=True).encode()).hexdigest()
    row=dict(kind='full',proof=proof,roles=list(panel.SEATS),blind_revision=grant)
    require(current is None or current==row,'原预扣任务与此次授权或材料不同')
    return row,current is not None


def run(a):
    require(a.panel_root and a.snapshot and a.destination and a.manifest,
            '需原项目、前轮、独立目录、新净稿与追加盲审授权')
    scope,parent,out,src=[Path(x).resolve() for x in (a.root,a.panel_root,a.destination,a.snapshot)]
    request=P.load(a.manifest)
    require(not Path(a.manifest).resolve().is_relative_to(src),'清单须留在净稿外')
    minutes=30 if a.minutes is None else a.minutes
    require(0<minutes<=120 and 1<=a.parallel<=len(panel.SEATS),'盲审时长或并行度无效')
    row,reused=plan(scope,parent,out,src,request)
    result=dict(dispatch=False,academic_only=True,publication_authorized=False,
                word_sha256=row['blind_revision']['word'],reserved=reused)
    if not a.execute:
        return result
    book=scope/'.rpw-review-budget.json'
    with P.locked(book):
        checked,reused=plan(scope,parent,out,src,request)
        require(checked==row,'等待期间原项目或材料变化')
        if not reused:
            records=P.load(book)
            records[str(out)]=row
            P.save(book,records)
    sealed=(out/'frozen.json').is_file()
    review=panel.review(src,out,parallel=a.parallel,seconds=minutes*60)
    panel.sealed(out,src)
    require(review.get('academic_only') is True,'缺学术盲审范围')
    return dict(result,dispatch=not sealed,reserved=True,review=review)
