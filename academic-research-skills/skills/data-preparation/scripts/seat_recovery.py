"""Inspect an interrupted attempt. Only an explicit execution can replace that one seat."""
import hashlib
import json
import os
from pathlib import Path
import re
import time

import independent as I
from independent import require
import panel
import phase_control as P


def interrupted(logs, attempt, role, tasks):
    require(re.fullmatch('[0-9a-f]{32}',attempt) and not logs.is_symlink(),'需原中断记录编号')
    old=logs/attempt
    require(not old.is_symlink() and not (logs/'completed.json').exists(),'已有回执或目录不符')
    require(list(logs.glob('*/process.json'))==[old/'process.json'],'已有其他执行记录，保留断点核查')
    for p in logs.glob('*/answer.md'):
        require(not p.is_symlink() and not p.stat().st_size,'已有答复，先核对回执')
    pid=P.load(old/'process.json')['pid']
    require(type(pid) is int and 1<pid<2**31,'进程记录不符')
    try:
        os.kill(pid,0)
    except ProcessLookupError:
        pass
    else:
        raise ValueError('原进程仍存在，禁止重复执行')
    prompt=old/'request.txt'
    stream=old/'events.jsonl'
    require(not prompt.is_symlink() and not stream.is_symlink() and
            panel.prompt_matches(I.sha(prompt),role,tasks),'任务或席位已变')
    started=[]
    last={}
    with stream.open() as events:
        for line in events:
            if not line.strip():
                continue
            last=json.loads(line)
            kind=last.get('type')
            require(kind!='turn.completed','原会话已完成，先恢复原回执')
            if kind=='thread.started':
                started.append(last['thread_id'])
    failed=last.get('type')=='turn.failed'
    reconnect=last.get('type')=='error' and 'reconnect' in str(last.get('message','')).lower()
    require(len(started)==1 and started[0] and (failed or reconnect),'中断原因不明，禁止重派')
    return dict(attempt=attempt,thread=started[0],log_sha=I.sha(stream),prompt=I.sha(prompt))


def halted(scope):
    if (scope/'PAUSE').exists():
        return True
    state=P.load(scope/'autonomy.json') if (scope/'autonomy.json').is_file() else {}
    return state.get('status') in ('paused','cancelled') or bool(state.get('deadline') and time.time()>=state['deadline'])


def inspect(root,role,src,attempt):
    require(role in panel.SEATS and not (root/'frozen.json').exists(),'仅恢复未封存轮次的原席位')
    scope=panel._scope(root)
    require(not halted(scope),'暂停或超出原预算')
    tasks=P.load(root/'assignments.json') if (root/'assignments.json').exists() else None
    require((tasks is not None)==(root/'review-lineage.json').is_file(),'缺原复审链')
    roles=list(panel.SEATS if tasks is None else tasks)
    require(role in roles and set(roles)<=set(panel.SEATS),'席位不在原派单中')
    snapshot=P.load(root/'snapshot.json')
    require(panel.manifest(src)==snapshot and all(not f.is_symlink() for f in src.rglob('*')),
            '净稿或附件已变，不能把旧轮当作新稿')
    record=P.load(scope/'.rpw-review-budget.json')[str(root)]
    proof=hashlib.sha256(json.dumps([snapshot,tasks],sort_keys=True).encode()).hexdigest()
    require(record['proof']==proof and record['roles']==roles,'原轮未预扣或版本、任务不符')
    for name in roles:
        inputs=root/name/'input'
        require(inputs.resolve()==inputs and all(not f.is_symlink() for f in inputs.rglob('*'))
                and panel.manifest(inputs)==snapshot,'送审副本变化')
        if tasks:
            require(P.load(root/name/'followup.json')==tasks[name],'任务已变')
    old=interrupted(root/('.receipts-'+role),attempt,role,tasks)
    return scope,tasks,roles,old


def recover(folder,role,snapshot,attempt,*,execute=False):
    root=Path(folder).resolve()
    src=Path(snapshot).resolve()
    result=dict(role=role,attempt=attempt,dispatch=False,publication_authorized=False)
    if not execute:
        _,_,_,result['interrupted']=inspect(root,role,src,attempt)
        return result
    require(role in panel.SEATS and (root/'snapshot.json').is_file(),'未找到原派单')
    with P.locked(root/'dispatch'):
        scope,tasks,roles,old=inspect(root,role,src,attempt)
        # Recheck the parent chain and all assignment proofs before any model call.
        panel.reserve(src,root,tasks)
        def retry(logs):
            require(interrupted(logs,attempt,role,tasks)==old,'中断凭据发生变化')
            return old
        receipt=I.child(root/role,panel.prompt(role,tasks),timeout=1800,
                        stop=lambda:halted(scope),retry=retry)
        require(receipt['thread']!=old['thread'],'恢复必须保留独立记录')
        result.update(dispatch=True,thread=receipt['thread'],interrupted=old,
                      missing=[r for r in roles if not (root/('.receipts-'+r)/'completed.json').is_file()])
        # The normal review command owns sealing. Never dispatch another seat here.
        return result
