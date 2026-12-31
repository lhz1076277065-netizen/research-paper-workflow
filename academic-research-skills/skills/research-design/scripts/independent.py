"""Isolated, resumable Codex calls. Each new attempt has its own log and thread."""
from pathlib import Path
import fcntl, hashlib, json, os, shutil, signal, subprocess, time, uuid
import phase_control as P

def sha(path):
    return P.A.digest(Path(path))
def require(test,message):
    if not test: raise ValueError(message)
def child(folder, prompt, timeout=3600, stop=None, readonly=False, *, retry=None):
    folder=Path(folder).resolve()
    folder.mkdir(exist_ok=True,parents=True)
    logs=folder.parent/('.receipts-'+folder.name)
    logs.mkdir(mode=0o700,exist_ok=True)
    ident=hashlib.sha256(prompt.encode()).hexdigest()
    with (logs/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        done=logs/'completed.json'
        # A scheduler may have been interrupted after the CLI wrote its final message.
        # Recover only a matching, completed attempt, never a partial transcript.
        if not done.exists() and retry is None:
            for x in sorted(logs.glob('*/answer.md'),reverse=True):
                req=x.parent/'request.txt'
                stream=x.parent/'events.jsonl'
                if not (req.exists() and stream.exists() and x.stat().st_size and sha(req)==ident):continue
                tid,finished=None,False
                with stream.open() as f:
                    for line in f:
                        try:evt=json.loads(line)
                        except ValueError:continue
                        if evt.get('type')=='thread.started':tid=evt['thread_id']
                        if evt.get('type') in ('turn.completed','turn.failed'):finished=evt['type']=='turn.completed'
                if tid and finished:
                    P.save(done,dict(thread=tid,prompt=ident,report=str(x),digest=sha(x),started=req.stat().st_mtime,
                                     ended=x.stat().st_mtime,log=str(stream),log_sha=sha(stream),recovered=True))
                    break
        if done.exists():
            require(retry is None,'席位已经完成，禁止重复调用')
            result=P.load(done)
            require(result['prompt']==ident and sha(result['report'])==result['digest'],'旧会话或报告有变更，保留原件另开版本')
            return result
        require(not stop or not stop(),'任务暂停，禁止新会话')
        previous=None
        if retry is not None:
            previous=retry(logs)
        elif (folder.parent/'snapshot.json').is_file():
            require(not any(logs.glob('*/process.json')),'本席已有运行记录，保留断点，禁止自动重复调用')
        cmd=shutil.which('codex')
        require(cmd,'需要已登录的 Codex CLI')
        attempt=logs/uuid.uuid4().hex
        attempt.mkdir()
        if previous:
            P.save(attempt/'interrupted.json',previous)
        (attempt/'request.txt').write_text(prompt)
        output=attempt/'answer.md'
        args=[cmd,'exec','--ephemeral','--skip-git-repo-check','--ignore-user-config','--sandbox',
              'read-only' if readonly else 'workspace-write','--json','-o',str(output),prompt]
        start=time.time()
        with (attempt/'events.jsonl').open('wb') as events,(attempt/'stderr.log').open('wb') as err:
            proc=subprocess.Popen(args,stdin=subprocess.DEVNULL,cwd=folder,stdout=events,stderr=err,
                pass_fds=(lock.fileno(),),start_new_session=True)
            P.save(attempt/'process.json',dict(pid=proc.pid,started=start))
            try:
                while proc.poll() is None:
                    if time.time()-start>=timeout or (stop and stop()):
                        raise TimeoutError('暂停或超过预算，保留断点')
                    time.sleep(1)
            finally:
                if proc.poll() is None:
                    try:
                        os.killpg(proc.pid,signal.SIGTERM)
                        proc.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid,signal.SIGKILL)
                        proc.wait()
                    except ProcessLookupError:pass
        tid=None
        with (attempt/'events.jsonl').open() as stream:
            for line in stream:
                try:event=json.loads(line)
                except ValueError:continue
                if event.get('type')=='thread.started':tid=event.get('thread_id')
        require(proc.returncode==0 and tid and output.exists() and output.stat().st_size,'会话未完成，检查 '+str(attempt))
        result=dict(thread=tid,prompt=ident,report=str(output),digest=sha(output),started=start,ended=time.time(),
                    log=str(attempt/'events.jsonl'),log_sha=sha(attempt/'events.jsonl'))
        P.save(done,result)
        return result
