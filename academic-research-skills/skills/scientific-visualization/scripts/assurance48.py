"""Read-only final file and receipt checks. No inference of approval or semantic truth."""
from pathlib import Path, PurePosixPath
import hashlib, io, zipfile, re, unicodedata
import capabilities as C
import professional_flow as F

GRAPHICS={'.png','.jpeg','.jpg','.tif','.tiff','.eps','.svg','.pdf','.emf','.wmf','.webp','.bmp','.gif'}
def require(ok,message):
    if not ok:raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def members(z,limit=1024**3):
    infos=[i for i in z.infolist() if not i.is_dir()]
    require(0<len(infos)<=10000 and sum(i.file_size for i in infos)<=limit,'归档无内容或超出检查容量')
    seen=set()
    for i in infos:
        n=i.filename
        key=unicodedata.normalize('NFC',n).casefold()
        require(key not in seen and '\\' not in n and not n.startswith('/') and not re.match('^[a-zA-Z]:',n)
                and all(p not in ('','.','..') for p in n.split('/'))
                and (i.external_attr>>16)&0o170000!=0o120000 and not i.flag_bits&1,'归档含歧义成员、链接或加密项')
        seen.add(key)
        yield n

def doc_parts(b):
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        entries={n:sha(z.read(n)) for n in members(z)}
    require('word/document.xml' in entries,'非有效主稿')
    return entries

def same_payload(a,b):
    """Only transport-level changes. Includes metadata, media, equations and references."""
    try:return doc_parts(Path(a).read_bytes())==doc_parts(Path(b).read_bytes())
    except (OSError,ValueError,zipfile.BadZipFile,RuntimeError,NotImplementedError):return False

def inventory(archive,word):
    files={};media={};main=[]
    with zipfile.ZipFile(archive) as z:
        for name in members(z):
            raw=z.read(name);h=sha(raw);files[name]=h
            if name.lower().endswith('.docx'):
                if h==word:main.append(name)
                for sub,d in doc_parts(raw).items():
                    if sub.startswith('word/media/'):media[name+'!'+sub]=d
    require(len(main)==1,'实际交付包中缺唯一同版 Word')
    art={k:h for k,h in files.items() if PurePosixPath(k).suffix.lower() in GRAPHICS}
    return dict(archive=F.ref(archive),manuscript=main[0],files=files,images={**art,**media})

def registered(root,dest,role,paths):
    """Resolve a bound receipt through the live project, never trust its own step claim."""
    root=Path(root).resolve();dest=Path(dest).resolve()
    pointer=root/'.research-v4/project.json'
    project=C.load(pointer)
    phase=(root/project['phase']).resolve()
    require(phase.is_relative_to(root),'阶段文件不在当前项目')
    state=C.load(phase)
    require(project['id']==state['id'],'当前项目指针不一致')
    task,=[t for t in state['v4']['tasks'] if t['id']==role and t.get('dir')]
    d=Path(task['dir']).resolve();a=C.load(d/'begin.json')
    require(d.parent==pointer.parent and d.name==a['id'] and a['phase']['id']==state['id']
            and Path(a['phase']['path']).resolve()==phase and a['capability']==role,'步骤与当前项目不符')
    ref=F.ref(dest/'native.json');require(dest.parent==d,'非当前项目步骤目录')
    if Path(a['v4']['native_first']['path']).resolve()==dest/'native.json':
        require(ref==a['v4']['native_first'],'已登记输入回执发生变化')
        expected=a['inputs']
    else:
        b=C.load(d/'finish.json')
        require(b['step_id']==a['id'] and ref==b['native_receipt']['output'],'未登记的输出回执')
        expected=b['outputs']
    require(expected==[F.ref(p) for p in paths],'步骤输入次序或文件发生变化')
    return a['id'],a['v4']['cache']

def archive_gate(spec,word,receipt):
    """Compare the actual package, attachment list, expression review and figure evidence."""
    v=inventory(spec['archive'],word)
    supplied={}
    for x in spec['files']:
        if x.get('scope','package')=='review-only':continue
        name=x.get('archive_name',Path(x['path']).name)
        require(name not in supplied,'交付成员重复')
        supplied[name]=F.ref(x['path'])['sha256']
    require(supplied=={k:h for k,h in v['files'].items() if k!=v['manuscript']},'压缩包与交付附件清单不一致')
    expr=receipt(spec['receipts']['final-expression'],'final-expression')
    require(any(x['sha256']==word for x in expr['outputs']),'最终表达未覆盖实际主稿')
    v['expression']=F.ref(spec['receipts']['final-expression'])
    decisions=spec['images']
    require(set(decisions)==set(v['images']),'图件、嵌图或非图说明与交付清单不一致')
    checks={};science=set()
    for n,h in v['images'].items():
        x=decisions[n]
        require(x['sha256']==h and x['reason'].strip(),'图件身份或判断依据缺失 '+n)
        if x['kind'] in ('portrait','document','decoration'):
            require(x['kind']!='document' or n.lower().endswith('.pdf'),'非文档类型')
            require(not re.search(r'(?i)(?:^|[/! _-])fig(?:ure)?[ _-]*s?\d|图\s*\d',n),'具名科研图不能跳过 '+n)
            continue
        require(x['kind']=='figure','未完成图件分类 '+n)
        f=x['receipt']
        if f not in checks:checks[f]=receipt(f,'scientific-visualization')
        b=checks[f]
        require(any(i['sha256']==h for i in b['inputs']+b['outputs']),'专业记录未绑定此图 '+n)
        require(all(isinstance(x.get(k),str) and x[k].strip() for k in ('location','data_check','print_check','figure_id')),'缺图号、位置、数据或刊印检查 '+n)
        F.verify(x['evidence'])
        methods=set()
        for key in ('input','output'):
            for call in C.load(b['native_receipt'][key]['path'])['calls']:
                q=C.load(call['record']['path'])
                if q['input']['sha256']==h and q['exit']==0:methods.add(call['tool'])
        suffix=Path(n).suffix.lower()
        if suffix in {'.png','.jpeg','.jpg','.tiff','.tif','.pdf','.eps','.svg'}:
            require('check_figure' in methods,'缺原件检查 '+n)
        if suffix=='.pdf':require('audit_pdf_text' in methods,'缺 PDF 文字检查 '+n)
        if not methods or suffix in ('.eps','.svg'):
            F.verify(x['preview'])
            require(x['conversion'].strip() and x['preview']['sha256']!=h,'缺独立预览与转换依据')
        science.add(n)
    v.update(figure_checks=sorted(science),visual_receipts=[F.ref(f) for f in checks],
             semantic_certification=False,author_approval_inferred=False)
    return v
