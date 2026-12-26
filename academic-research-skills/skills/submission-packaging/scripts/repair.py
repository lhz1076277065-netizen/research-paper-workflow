"""Evidence triage and reversible repairs, with explicit terminal and recoverable states."""
import json, re, time, shutil
from pathlib import Path
from urllib.parse import quote
from difflib import SequenceMatcher
import source_audit as A
import phase_control as P
import independent as I

def tasks(phase):
    out=[]
    for entry in phase.get('v4',{}).get('tasks',[]):
        if not entry.get('dir'):continue
        folder=Path(entry['dir'])
        if not (folder/'finish.json').exists():continue
        done=P.load(folder/'finish.json')
        pub=done.get('publication') or {}
        review=done.get('story') or {}
        def item(kind,subject,action):
            out.append(dict(id=entry['id']+'/'+str(subject),role=entry['id'],kind=kind,subject=subject,
                            origin=str(folder/'finish.json'),action=action,requires_recheck=True))
        if review.get('verdict')=='revise':
            item('revision','review',review.get('critique') or '逐条复审')
        if pub.get('clear') is False:
            for n in pub.get('blocked',[]):
                item('citation',n,'查原文、查作者和论断，纠错后重验')
            for x in pub.get('gaps',[]):
                item('coverage',x,'修复正文缺失、附录或版本问题')
            if not pub.get('blocked') and not pub.get('gaps'):
                item('eligibility','venue' if 'journal' in pub else 'references','核对当前官网、选刊或补齐书目。无授权不得提交。')
    return out

def doi_record(doi):
    safe=quote(doi,safe='/;()')
    logs=[]
    for prefix in ('https://api.crossref.org/works/','https://api.datacite.org/dois/','https://api.openalex.org/works/https://doi.org/'):
        meta,data=A.get(prefix+safe)
        logs.append(meta)
        if not data:continue
        if 'datacite' in prefix:
            v=data.get('data',{}).get('attributes',{})
            r=dict(doi=v.get('doi',''),authors=[a.get('name','') for a in v.get('creators',[])],
                   year=v.get('publicationYear'),publication=v.get('publisher'),title=' '.join(a.get('title','') for a in v.get('titles',[])))
        else:r=A.flatten(data.get('message',data))
        if r.get('doi','').casefold()==doi.casefold() and r.get('title'):return logs,r
    return logs,None

def audit(paper,folder,online=True):
    """Refresh DOI landing records on material changes. Do not auto-approve a source."""
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    text=A.extract(paper)
    body,refs=A.records(text)
    coverage=A.coverage(text)
    rows=[]
    for r in refs+[dict(id='data-'+str(i),doi=d) for i,d in enumerate(coverage['appendix_dois'],1)]:
        p=folder/(str(r['id'])+'.json')
        if p.exists():
            row=P.load(p)
            if row['ref']==r and row['online']==online and 0<=time.time()-row['at']<604800 and row.get('metadata'):
                rows.append(row);continue
        logs=[];match=None
        if online:
            if r['doi']:
                logs,match=doi_record(r['doi'])
            else:
                data=A.query(r)
                logs=data['attempts']
                match=next((x for x in data['candidates'] if x['similarity']>=.97),None)
        flags=['unverified'] if not match else []
        if match and 'title' in r:
            flags=A.differences(r,match)
        row=dict(ref=r,attempts=logs,metadata=match,flags=flags,at=time.time(),online=online,
                 support='requires_fulltext',status='needs_revision' if flags else 'inspect_original')
        if p.exists():p.rename(folder/(p.stem+'-'+str(time.time_ns())+'.prior'))
        P.save(p,row)
        rows.append(row)
    report=dict(paper=I.sha(paper),coverage=coverage,rows=rows)
    P.save(folder/'audit.json',report)
    return report

def correct_dois(text,items):
    """Only unique author/title/year/venue matches. Leave rejected proposals and all claims intact."""
    body,refs=A.records(text)
    revisions=[]
    for ref in refs:
        candidates=items.get(str(ref['id']),[])
        if not ref['doi'] or text.count(ref['raw'])!=1:continue
        valid={x['doi'].lower() for x in candidates if x.get('doi') and
               re.fullmatch(r'10\.\d{4,9}/[^\s]+',x['doi']) and
               set(A.differences(ref,x))=={'doi'}}
        if len(valid)!=1:continue
        doi=valid.pop()
        updated=ref['raw'].replace(ref['doi'],doi)
        text=text.replace(ref['raw'],updated)
        revisions.append(dict(id=ref['id'],before=ref['raw'],after=updated,status='recheck_required'))
    return text,revisions
