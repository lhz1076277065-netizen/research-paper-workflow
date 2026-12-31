"""Offline repository provenance. Evidence coverage is not a scientific verdict."""
from pathlib import Path
from collections import Counter
import zipfile
import capabilities as C
import professional_flow as F
import workflow as W
from assurance48 import require

ERRORS=(OSError,ValueError,KeyError,AttributeError,TypeError,IndexError,RuntimeError,zipfile.BadZipFile)
WORD_OUTPUT={'manuscript-writing','final-expression'}
WORD_INPUT={'manuscript-review','citation-audit','submission-packaging'}
def bound(role,rec,h):
    if role in WORD_OUTPUT:return any(x['sha256']==h for x in rec['outputs'])
    if role in WORD_INPUT:
        if role=='manuscript-review':return any(x['sha256']==h for x in rec['inputs'])
        return (rec.get('publication') or {}).get('paper',{}).get('sha256')==h
    return None

def summarize_native(b):
    calls={}
    r=b.get('native_receipt') or {}
    for side in ('input','output'):
        if side not in r:continue
        F.verify(r[side])
        for c in C.load(r[side]['path'])['calls']:
            ref=c['record'];F.verify(ref)
            p=C.load(ref['path'])
            calls[ref['sha256']]=dict(tool=c['tool'],repository=c['repo'],commit=p['commit'],
                input_sha256=p['input']['sha256'],exit=p['exit'],status=p['status'],record=ref['path'])
    return calls

def inspect_phase(file,project,word,index):
    st=C.load(file)
    if st['id']!=project:
        parent=st['parent_project']
        F.verify(parent['project'])
        require(parent['id']==project==C.load(parent['project']['path'])['id'],'阶段不属于所选项目')
    require(st.get('v4') and st.get('status') in ('active','completed','paused','stopped','cancelled','failed','closed','blocked','aborted','superseded'),'未识别的阶段')
    try:statuses=W.assess(st)
    except ERRORS as e:statuses={t['id']:'invalid graph: '+str(e) for t in st['v4']['tasks']}
    rows=[]
    for t in st['v4']['tasks']:
        role=t['id'];status=statuses.get(role,'unknown')
        row=dict(role=role,state=status,phase=str(file),phase_id=st['id'],verified=False,current=False,phase_status=st['status'])
        rows.append(row)
        if not t.get('dir'):continue
        try:
            d=Path(t['dir']);a=C.load(d/'begin.json')
            require(a['capability']==role and a['phase']['id']==st['id'] and Path(a['phase']['path']).resolve()==file,'步骤身份不符')
            src=a['source']
            row.update(begin=str(d/'begin.json'),source=src['id'],repository=src['repository'],commit=src['commit'],
                       purpose=a.get('purpose'),step=a['id'],work_kind=a.get('work_kind'),primary=index['professional_routes'][role]['primary']==src['id'])
            if not (d/'finish.json').is_file():
                row['state']='incomplete';continue
            b=C.load(d/'finish.json')
            row.update(finish=F.ref(d/'finish.json'),mode=b['use']['mode'],match=bound(role,b,word),
                       work=b['work_report'],outputs=b['outputs'])
            if status!='verified':F.check(index,a,b)
            require(a['id']==b['step_id'] and b['capability']==role and b['use']['id']==src['id'],'步骤身份不符')
            calls=summarize_native(b)
            row.update(verified=True,processes=calls,
                       current=status=='verified' and st['status'] in ('active','completed') and a['purpose']=='formal'
                       and a.get('work_kind','primary')=='primary' and row['match'] is not False)
        except ERRORS as e:row['error']=str(e)
    return rows

def audit(spec):
    index=C.load(C.index_path());routes=index['professional_routes']
    paper=F.ref(spec['paper']);required=spec.get('required',W.FULL+['journal-intelligence','submission-packaging'])
    require(isinstance(required,list) and required and set(required)<=routes.keys(),'未识别的审计范围')
    project=spec['project_id'];files=sorted({Path(x).resolve() for x in spec['phases']})
    require(project and any(C.load(p)['id']==project for p in files if p.is_file()),'缺项目主阶段')
    rows=[];errors=[]
    for file in files:
        try:rows.extend(inspect_phase(file,project,paper['sha256'],index))
        except ERRORS as e:errors.append(dict(file=str(file),reason=str(e)))
    counts=Counter(row['step'] for row in rows if row.get('step'))
    for row in rows:
        if counts.get(row.get('step'),0)>1:
            row.update(current=False,error='重复步骤身份')
    states={}
    for role in routes:
        group=[x for x in rows if x['role']==role]
        states[role]=('current' if any(x['current'] for x in group) else
            'other-version' if any(x['verified'] and x.get('match') is False for x in group) else
            'historical-or-limited' if any(x['verified'] for x in group) else
            'unverified' if any(x.get('finish') for x in group) else
            'incomplete' if any(x.get('begin') for x in group) else 'no-receipt')
    missing=[k for k in required if states[k]!='current']
    return dict(version='4.9.1',project_id=project,paper=paper,scope=required,stages=states,
                missing=missing,covered=not missing and not errors,phase_errors=errors,
                rows=rows,semantic_certification=False,submission_authorized=False)
