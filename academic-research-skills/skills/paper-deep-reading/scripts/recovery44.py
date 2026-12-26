"""Opt-in per-project local wakeups. Does not change power, global settings or startup shells."""
from pathlib import Path
import os,plistlib,sys,subprocess,hashlib,shutil
import independent as I
import phase_control as P

def config(root):
    root=Path(root).resolve()
    label='local.academic.v44.'+hashlib.sha256(str(root).encode()).hexdigest()[:20]
    python=Path(sys.executable)
    path=root/'wake.plist'
    return path,dict(Label=label,RunAtLoad=True,StartInterval=120,
        WorkingDirectory=str(root),StandardOutPath=str(root/'wake.log'),StandardErrorPath=str(root/'wake.err'),
        ProgramArguments=[str(python),'-B',str(Path(__file__).with_name('workflow.py').resolve()),'tick','--root',str(root)],
        EnvironmentVariables={'PATH':os.environ.get('PATH','/usr/bin:/bin'),'HOME':str(Path.home())})
def install(root):
    I.require(shutil.which('launchctl'),'此系统无 launchctl，可用外部任务定时运行 tick')
    path,conf=config(root)
    I.require((root/'autonomy.json').is_file(),'先启动独立科研项目')
    dest='gui/'+str(os.getuid())
    if path.exists():I.require(plistlib.loads(path.read_bytes())==conf,'已有不一致的唤醒设置')
    else:
        with path.open('xb') as f:plistlib.dump(conf,f)
    key=dest+'/'+conf['Label']
    if subprocess.run(['launchctl','print',key],capture_output=True).returncode!=0:
        subprocess.run(['launchctl','bootstrap',dest,str(path)],check=True)
    subprocess.run(['launchctl','print',key],capture_output=True,check=True)
    return {'registered':key,'scope':'current login only','interval':120}
def remove(root):
    path,conf=config(root)
    key='gui/'+str(os.getuid())+'/'+conf['Label']
    I.require(path.exists() and plistlib.loads(path.read_bytes())['Label']==conf['Label'],'未注册本项目')
    if subprocess.run(['launchctl','print',key],capture_output=True).returncode==0:
        subprocess.run(['launchctl','bootout',key],check=True)
    return {'unregistered':key}
