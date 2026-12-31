"""Pinned local repository programs. A guide, self-report or --help cannot count as a run."""
import csv,hashlib,json,math,os,shutil,subprocess,sys,time,uuid,re
from pathlib import Path
import capabilities as C
import professional_flow as F
import source_audit as A
import native_review as Review
import native46 as V
import tempfile
HERE=Path(__file__).resolve().parent
PINS=C.load(HERE.parent/'assets/native-pins.json')
INDEX=C.load(C.index_path())
CACHE=Path.home()/'.codex/academic-research-source-cache'
ENV=Path.home()/'.cache/research-workflow/native45/bin/python'
WORKER=HERE/'native_worker.py'
PREVIEW=HERE/'native_preview.py'
TOOLS={
 'prepare_slide_prompts':'codex-ppt','results_validation_check':'paperspine-workbench',
 'validate_authorship':'kdense-writing','randomization':'kdense-design',
 'source_worker':'researchstudio-search','extract_metadata':'kdense-citation',
 'tabular_profile':'kdense-eda','missingness_leakage_audit':'kdense-eda','distribution_sensitivity':'kdense-eda',
 'eda_analyzer':'kdense-eda','image_inspector':'kdense-eda','assumption_checks':'kdense-statistics',
 'profile_data':'scipilot-figure','check_figure':'scipilot-figure','visual_qa':'scipilot-figure',
 'lint_manuscript':'kdense-writing','validate_reader_math':'nature-reader','postprocess':'researchstudio-search',
 'validate_citations':'kdense-citation','format_bibtex':'kdense-citation','validate_format':'kdense-venue',
 **{Path(n).stem:x['id'] for n,x in PINS.items()}}
DATA={'data-discovery','data-preparation','research-design','analysis-execution','robustness-reproducibility','scientific-visualization','workbench'}
PAPER={'research-intake','paper-deep-reading','manuscript-writing','manuscript-review','submission-packaging','publication-stewardship','final-expression','peer-review-response','ethics-protocol','workbench'}
CITE={'citation-audit','literature-discovery','topic-novelty','manuscript-review','submission-packaging','manuscript-writing','workbench'}
VIS={'scientific-visualization','manuscript-review','submission-packaging','presentation','workbench'}
def need(ok,why):
    if not ok:raise ValueError('原生执行 · '+why)
def resolve(name,cache):
    uid=TOOLS[name];cap=C.entry(INDEX,uid)
    file=name+'.py'
    pin=PINS.get(file) or next(i for i in cap['required_files'] if Path(i['path']).name==file)
    for root in (Path(cache),CACHE):
        p=C.path_under(root/uid/cap['commit'],pin['path'])
        if p.is_file():
            need(not p.is_symlink() and C.blob(p.read_bytes())==pin['blob'],'上游摘要不符 '+str(p))
            return cap,p,pin
    raise ValueError('请恢复固定版本的原生程序 '+uid+'/'+pin['path'])

def dependencies(path):
    items=C.load(path)
    need(isinstance(items,list) and items,'缺具体证据项')
    paths=[]
    for item in items:
        rel=item['source']
        f=(path.parent/rel).resolve()
        need(f.is_relative_to(path.parent) and f.is_file() and not Path(rel).is_absolute() and '..' not in Path(rel).parts and Path(rel).name==rel,'证据应为同目录内的单个文件名')
        if F.ref(f) not in paths:paths.append(F.ref(f))
    return paths

def numeric(path):
    with path.open(encoding='utf-8-sig',newline='') as stream:
        reader=csv.DictReader(stream,delimiter='\t' if path.suffix.lower()=='.tsv' else ',')
        cols={k:set() for k in reader.fieldnames or [] if k and not k.startswith('-') and not re.search(r'(?i)(?:^|_)(?:id|year|date|club|child|site|name|email|phone|arm|code|index)(?:$|_)',k)}
        for i,row in enumerate(reader):
            for key,distinct in cols.items():
                if len(distinct)>=4:continue
                try:v=float(row.get(key))
                except (TypeError,ValueError):continue
                if math.isfinite(v):distinct.add(v)
            if i>=9999:break
    return [k for k,v in cols.items() if len(v)>=4]

def plan(role,paths):
    paths=list(paths)
    with tempfile.TemporaryDirectory() as tmp:
        meta,views,invalid=V.inspect(paths,role,Path(tmp),role=='paper-audit' or role in DATA)
        if invalid:raise ValueError(invalid[0]['reason'])
        return _plan(role,paths,meta,views)

def _plan(role,paths,meta=None,views=None,modern=True,*,replay_legacy=False):
    # meta=None is the immutable v4.5 planning rule for historical receipts.
    jobs=[];all_roles=role=='paper-audit'
    def add(tool,*args):jobs.append(dict(tool=tool,path=str(p),args=list(args)))
    for p in dict.fromkeys(Path(v).resolve() for v in paths):
        suffix=p.suffix.lower()
        if meta is not None and (p not in meta or meta[p]['purpose']=='source'):
            continue
        kind=meta[p]['purpose'] if meta is not None else None
        if modern and kind in ('preview','portrait'):continue
        if modern and suffix in ('.eps','.svg') and (all_roles or role in VIS):add('check_figure')
        if p.name=='panel-layout.json' and (all_roles or role in VIS):add('audit_panel_alignment')
        if p.name=='results_validation.md':
            add('results_validation_check')
            continue
        if p.name=='slides-spec.json' and (all_roles or role=='presentation'):add('prepare_slide_prompts')
        if p.name=='authorship.json' and (all_roles or role in PAPER):add('validate_authorship')
        if p.name=='randomization.json' and role=='research-design':add('randomization')
        if suffix in ('.csv','.tsv') and (all_roles or role in DATA):
            if p.stat().st_size>512*1024**2:raise ValueError('表格超过原生工具限制，先生成可追溯分片')
            add('tabular_profile')
            add('missingness_leakage_audit')
            add('distribution_sensitivity')
            if all_roles or role in {'data-preparation','data-discovery'}:add('eda_analyzer')
            if all_roles or role=='scientific-visualization':add('profile_data')
            if all_roles or role in {'analysis-execution','robustness-reproducibility'}:
                columns=numeric(views.get(p,p) if views is not None else p)
                if columns:add('assumption_checks',*columns)
        if suffix in ('.txt','.md','.markdown','.docx') and (all_roles or role in PAPER|CITE):
            try:text=A.extract(p) if suffix=='.docx' else p.read_text(encoding='utf-8-sig')
            except (ValueError,UnicodeError):continue
            if not text.strip() or (suffix=='.txt' and len(text)<80 and not all_roles and (meta is None or not V.SENSITIVE.search(p.stem))):continue
            if all_roles or role in PAPER:
                add('lint_manuscript')
                add('check_acronyms')
                add('publication_surface_check')
                if all_roles or role in {'paper-deep-reading','manuscript-review','workbench'}:add('validate_reader_math')
            if all_roles or role in CITE:
                try:refs=A.records(text,replay_legacy=replay_legacy)[1]
                except ValueError:refs=[]
                if refs:
                    for t in ['postprocess','format_bibtex','validate_citations','format-checker']:add(t)
        if suffix=='.bib' and (all_roles or role in CITE):
            for t in ['format_bibtex','validate_citations','format-checker']:add(t)
        if suffix in ('.png','.jpg','.jpeg','.tif','.tiff') and (all_roles or role in VIS):
            add('check_figure');add('image_inspector')

        if suffix=='.pdf' and (all_roles or role in VIS|{'journal-intelligence'}):
            named=re.search(r'(?i)(?:^|[\W_])(?:fig(?:ure)?s?|panel|plot|chart|graph)(?=$|[\W_\d]|s?\d)|图',p.stem)
            selected=(kind=='figure' or (not meta[p].get('sidecar_sha256') and
                      (named or role=='scientific-visualization' and not V.SENSITIVE.search(p.stem)
                       and not re.fullmatch('config|response|proof|supplement',p.stem,re.I)))) if modern and meta is not None else re.search(r'(?i)fig|figure|图',p.stem)
            if selected:add('check_figure');add('audit_pdf_text');add('visual_qa');add('validate_format')
            else:add('validate_format')
        if suffix in ('.py','.r') and (role=='scientific-visualization' or (all_roles and re.search('plot|figure|draw',p.stem,re.I))):add('validate_figure')
        if p.name=='public-query.json' and (all_roles or role in {'literature-discovery','topic-novelty','citation-audit'}):
            query=C.load(p)
            need(set(query)=={'title','doi'} and re.fullmatch(r'10[.]\d{4,9}/[-a-zA-Z0-9._();:/]+',query['doi']) and 5<=len(query['title'])<=500,'仅接受已公开题名与 DOI')
            add('source_worker',query['title'])
            add('extract_metadata',query['doi'])
        if suffix=='.json' and (all_roles or role=='robustness-reproducibility') and p.name=='evidence-claims.json':add('evidence_check',*dependencies(p))
    return jobs

def bib_authors(raw):
    # Only split after an initials block. Commas inside "surname, initials" stay.
    parts=re.split(r'(?<=\.),\s*(?:(?:and|&)\s+)?(?=[^,]+,\s*[A-ZÀ-Þ]\.|et al[.])',raw)
    return ' and '.join('others' if t.strip()=='et al.' else t.strip() for t in parts)

def adapt(p,d,tool,legacy=False,review=True,modern=True,*,replay_legacy=False):
    source=d/('input'+p.suffix.lower())
    if tool=='evidence_check':
        for dep in dependencies(p):
            target=d/Path(dep['path']).name
            need(not target.exists() and target.name not in ('input.json','stdout.log','stderr.log','process.json'),'证据文件重名')
            shutil.copyfile(dep['path'],target) if not target.exists() else None
        if legacy:
            shutil.copyfile(p,source)
        else:
            claims=C.load(p)
            for idx,item in enumerate(claims):
                f=d/item['source']
                if f.suffix.lower() not in ('.csv','.tsv'):continue
                with f.open(encoding='utf-8-sig',newline='') as stream:
                    rows=list(csv.reader(stream,delimiter='\t' if f.suffix.lower()=='.tsv' else ','))
                need(len(rows)>1 and all(len(row)==len(rows[0]) for row in rows),'证据表不完整')
                if 'row' in item or 'column' in item:
                    need(type(item.get('row')) is int and 1<=item['row']<len(rows) and rows[0].count(item.get('column'))==1,'引用坐标不符')
                    cells=[rows[item['row']][rows[0].index(item['column'])]]
                else:cells=[cell for row in rows[1:] for cell in row]
                target=d/f'cells-{idx}.txt'
                need(not target.exists(),'证据材料重名')
                target.write_text('\n'.join(json.dumps(v,ensure_ascii=False) for v in cells)+'\n')
                item['source']=target.name
            source=d/'claims.json'
            source.write_text(json.dumps(claims,ensure_ascii=False))
    elif tool=='results_validation_check':
        source=d/p.name;shutil.copyfile(p,source)
    elif tool in ('format_bibtex','validate_citations','format-checker','postprocess') and p.suffix.lower()!='.bib':
        refs=A.records(A.extract(p),replay_legacy=replay_legacy)[1]
        if tool=='postprocess':
            source=d/'records.json'
            source.write_text(json.dumps([dict(title=r['title'],doi=r['doi'],source='manuscript') for r in refs],ensure_ascii=False))
        else:
            source=d/'extracted.bib'
            lines=[]
            for r in refs:
                fields=dict(title=r['title'],author=r['authors'] if legacy else bib_authors(r['authors']),year=r['year'][:4],doi=r['doi'],howpublished=r['publication'])
                lines.append('@misc{ref'+str(r['id'])+',\n'+',\n'.join(k+' = {'+v.replace('{','').replace('}','')+'}' for k,v in fields.items() if v)+'\n}')
            source.write_text('\n\n'.join(lines)+'\n')
    elif tool in ('lint_manuscript','check_acronyms','validate_reader_math') or (tool=='publication_surface_check' and p.suffix.lower() in ('.txt','.markdown')):
        source=d/'text.md';source.write_text(Review.annotate(p,d,tool) if review and tool in ('check_acronyms','lint_manuscript') else A.extract(p))
    else:shutil.copyfile(p,source)
    if modern and tool=='lint_manuscript' and p.suffix.lower()=='.docx':Review.running_digests(p,d)
    return source

def command(name,script,source,d,args,modern=True):
    py=str(ENV if ENV.is_file() else sys.executable)
    cmd=[py,'-B','-s',str(script)]
    if modern and name=='visual_qa':cmd=[py,'-B','-I',str(PREVIEW),str(script)]
    x=str(source);root=str(d)
    if name in ('postprocess','assumption_checks','format-checker'):return [py,'-I','-B',str(WORKER),str(script),x,*args]
    if name in ('tabular_profile','eda_analyzer','distribution_sensitivity','missingness_leakage_audit','image_inspector'):return cmd+[x,'--root',root]
    if name=='randomization':return [py,'-I','-B',str(WORKER),str(script),x]
    if name=='source_worker':return cmd+['--source','crossref','--queries-json',json.dumps(args),'--start-year','1900','--end-year',str(time.gmtime().tm_year),'--max-results','5','--out','output.json']
    if name=='extract_metadata':return cmd+['--doi',args[0],'--format','json']
    return cmd+{
        'audit_panel_alignment':[x,'--json','--strict'],
        'results_validation_check':[root,'--json'],'validate_authorship':[x],
        'prepare_slide_prompts':['--spec',x,'--out-dir','deck'],
        'validate_reader_math':[x,'--json'],'check_acronyms':['--input',x,'--json-out','output.json']+Review.flags(d,name),
        'publication_surface_check':[root,'--source',x,'--json'],'lint_manuscript':[x]+Review.flags(d,name),
        'profile_data':[x,'--json'],'check_figure':[x],'visual_qa':[x,'--preview','preview.png'],
        'validate_format':['--file',x,'--check','fonts,metadata'],'audit_pdf_text':[x,'--json'],
        'validate_figure':[x,'--json'],'validate_citations':[x,'--report','output.json'],
        'format_bibtex':[x,'-o','formatted.bib'],'evidence_check':[root,'--batch',x]
    }[name]

def evaluate(name,exitcode,d,review=True):
    out=(d/'stdout.log').read_text(errors='replace')
    err=(d/'stderr.log').read_text(errors='replace')
    if 'Traceback (most recent call last)' in err or exitcode not in (0,1):return 'failed'
    if name=='prepare_slide_prompts':return 'executed' if exitcode==0 and (d/'deck/slide_jobs.json').is_file() else 'failed'
    if name=='visual_qa':return 'executed' if exitcode==0 and (d/'preview.png').is_file() and (d/'preview.png').read_bytes().startswith(b'\x89PNG') else 'failed'
    if name=='format_bibtex':return 'executed' if exitcode==0 and (d/'formatted.bib').is_file() and '@' in (d/'formatted.bib').read_text() else 'failed'
    if name in ('check_figure','validate_format'):
        if not out.strip() or 'Error:' in out:return 'failed'
        if not exitcode and name=='check_figure' and (d/'pdffonts.txt').exists() and Review.font_match(out,(d/'pdffonts.txt').read_text()):return 'executed'
        return 'findings' if exitcode or re.search('WARN|FAIL|MANUAL|⚠|❌',out,re.I) else 'executed'
    try:obj=json.loads((d/'output.json').read_text() if name in ('check_acronyms','validate_citations','source_worker') else out)
    except (OSError,ValueError):return 'failed'
    if not isinstance(obj,dict) or not obj or obj.get('status') in ('not_checked','input_error') or obj.get('error'):return 'failed'
    if name in ('source_worker','extract_metadata'):
        doi=C.load(d/'input.json')['doi'].lower()
        if name=='source_worker':
            if obj.get('errors') and not obj.get('papers'):return 'failed'
            return 'executed' if any(str(x.get('doi','')).lower()==doi for x in obj['papers']) else 'findings'
        return 'executed' if exitcode==0 and obj.get('count')==1 and str(obj['entries'][0].get('doi','')).lower()==doi else 'failed'
    if name=='audit_panel_alignment':
        if not obj.get('auditable') or not obj.get('summary',{}).get('comparisons'):return 'failed'
        return 'executed' if not exitcode and obj.get('verdict')=='PASS' else 'findings'
    if review and name=='validate_figure':
        checks=obj.get('findings',[])
        if not checks or not isinstance(checks,list):return 'failed'
        summary=obj.get('summary',{})
        if exitcode or summary.get('ready') is not True or any(x.get('level')!='PASS' for x in checks):return 'findings'
        return 'executed' if summary.get('counts')=={'PASS':len(checks),'WARN':0,'FAIL':0} else 'failed'
    if review and name=='format-checker' and not exitcode and (d/'extracted.bib').exists() and Review.only_others(obj,d/'extracted.bib'):return 'executed'
    if name=='lint_manuscript' and not obj.get('summary',{}).get('lines_checked'):return 'failed'
    if exitcode and name not in ('results_validation_check','validate_authorship','validate_reader_math','lint_manuscript','publication_surface_check','audit_pdf_text','validate_figure','validate_citations','evidence_check'):return 'failed'
    if name=='lint_manuscript' and (d/'identity-surfaces.json').exists() and (Review.pending_identity(d) if (d/'running-digests.json').is_file() else C.load(d/'identity-surfaces.json')):return 'findings'
    if name=='lint_manuscript' and (d/'review.json').exists() and any(t.get('status')=='limited' for t in C.load(d/'review.json').get('declarations',[])):return 'findings'
    if exitcode or obj.get('status')=='partial' or obj.get('issues') or obj.get('findings') or obj.get('warnings') or obj.get('errors'):return 'findings'
    return 'executed'

def ref(p):
    import artifact_io
    return dict(path=str(p),sha256=artifact_io.digest(p))
def run_one(job,d,cache,view=None):
    p=Path(job['path'])
    if view is None and p.suffix.lower() in V.TABLES:
        with tempfile.TemporaryDirectory() as tmp:
            m=V.purpose(p,'data-preparation')
            supplied,_=V.table(p,Path(tmp)/('view'+p.suffix),m['declared'])
            return run_one(job,d,cache,supplied)
    d.mkdir()
    name=job['tool'];p=Path(job['path'])
    cap,script,pin=resolve(name,cache)
    # Execute only pinned bytes. Use a separate code directory to prevent local import shadowing.
    code=d/'program';code.mkdir()
    for item in [pin]+[f for f in cap['required_files'] if f['path'].endswith('.py') and Path(f['path']).parent==Path(pin['path']).parent and f['path']!=pin['path']]:
        src=script.parent/Path(item['path']).name
        need(C.blob(src.read_bytes())==item['blob'],'程序依赖发生变化 '+str(src))
        shutil.copyfile(src,code/src.name)
    source=adapt(view or p,d,name)
    cmd=command(name,code/script.name,source,d,job['args'])
    env=dict(PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin',HOME=str(d),MPLBACKEND='Agg',MPLCONFIGDIR=str(d.parent/'mpl'),LANG='en_US.UTF-8',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
    meta=dict(job=job,repository=cap['repository'],commit=cap['commit'],upstream=pin['path'],blob=pin['blob'],input=F.ref(p),prepared=ref(source),script=ref(script),command=cmd,cwd=str(d),started_ns=time.time_ns())
    if str(PREVIEW) in cmd:meta['bridge']=ref(PREVIEW)
    if str(WORKER) in cmd:meta['worker']=ref(WORKER)
    timeout=False
    with (d/'stdout.log').open('wb') as out,(d/'stderr.log').open('wb') as err:
        proc=subprocess.Popen(cmd,cwd=d,stdout=out,stderr=err,env=env,stdin=subprocess.DEVNULL)
        try:rc=proc.wait(timeout=120)
        except subprocess.TimeoutExpired:
            proc.kill();proc.wait();rc=-1;timeout=True
    if name=='check_figure' and source.suffix=='.pdf':Review.inspect_pdf(source,d)
    status=evaluate(name,rc,d)
    meta['diagnostics']=Review.triage(name,d,status)
    meta['outcome']=V.outcome(name,rc,status,timeout)
    meta.update(pid=proc.pid,ended_ns=time.time_ns(),exit=rc,status=status,
                files=[ref(f) for f in sorted(d.rglob('*')) if f.is_file()])
    F.save_new(d/'process.json',meta)
    return meta

def _runtime():
    exe=Path(ENV if ENV.is_file() else sys.executable).resolve()
    return dict(V.runtime(),interpreter=ref(exe),dispatcher=ref(Path(__file__))['sha256'])

def _reuse_origin(candidate,report,jobs,cache,views):
    """Return only original, fully verified receipts for path-independent tabular jobs."""
    if not candidate or not jobs or any(j['tool'] not in V.PURE for j in jobs):
        return None
    if any(x['purpose']!='table' for x in report['materials']):
        return None
    try:
        F.verify(candidate)
        prior=C.load(candidate['path'])
        if prior.get('origin') or prior.get('status')!='executed' or prior.get('errors'):
            return None
        for k in ('policy','step','role','materials','runtime'):
            if prior.get(k)!=report[k]:return None
        if [x['sha256'] for x in prior['inputs']]!=[x['sha256'] for x in report['inputs']]:
            return None
        if len(prior['calls'])!=len(jobs) or len(prior['inputs'])!=len(report['materials']):
            return None
        # Validate the original in its own directory. Only the raw input path may be rebound.
        mapping={new['path']:old for new,old in zip(report['inputs'],prior['inputs'])}
        for i,(job,item) in enumerate(zip(jobs,prior['calls'])):
            declared=mapping[job['path']]
            if Path(declared['path']).suffix.lower()!=Path(job['path']).suffix.lower():return None
            _verify_one(prior,Path(candidate['path']),cache,i,job,item,views,declared)
    except (OSError,ValueError,KeyError,TypeError,IndexError):
        return None
    return prior

def dispatch(role,paths,folder,cache=CACHE,step=None,network=False,reuse=None):
    paths=list(paths)
    inputs=[F.ref(p) for p in paths]
    folder=Path(folder).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        meta,views,invalid=V.inspect(paths,role,Path(tmp),role=='paper-audit' or role in DATA)
        jobs=_plan(role,paths,meta,views)
        need(network or not any(j['tool'] in ('source_worker','extract_metadata') for j in jobs),'公开元数据检索须显式启用 --network')
        folder.mkdir(mode=0o700,parents=True,exist_ok=False)
        report=dict(role=role,step=step,inputs=inputs,calls=[],policy=V.POLICY,materials=list(meta.values()),
                    runtime=_runtime(),errors=list(invalid),claims_verified=False)
        if invalid:
            F.save_new(folder/'quarantine.json',invalid)
        prior=_reuse_origin(reuse,report,jobs,cache,views) if not invalid else None
        if prior:
            report.update(origin=reuse,calls=prior['calls'],new_processes=0)
        else:
            for i,j in enumerate(jobs):
                d=folder/f"{i+1:03}-{j['tool']}"
                try:
                    run=run_one(j,d,cache,views.get(Path(j['path'])))
                except OSError as e:
                    report['errors'].append(dict(path=j['path'],tool=j['tool'],reason=str(e),
                                               action='inspect_runtime',retryable=False))
                    continue
                report['calls'].append(dict(tool=j['tool'],repo=run['repository'],status=run['status'],
                       diagnostics=run['diagnostics'],outcome=run['outcome'],record=ref(d/'process.json')))
            report['new_processes']=len(report['calls'])
        if inputs!=[F.ref(p) for p in paths]:
            report['errors'].append(dict(reason='运行中输入已改变，不能复用',action='freeze_input',retryable=False))
    bad=report['errors'] or any(c['status']=='failed' for c in report['calls'])
    report['status']='failed' if bad else ('executed' if report['calls'] else 'not_applicable')
    receipt=folder/'native.json'
    F.save_new(receipt,report)
    return ref(receipt)

def verify(receipt,role,paths,step=None,cache=CACHE):
    F.verify(receipt)
    manifest=Path(receipt['path'])
    data=C.load(manifest)
    paths=list(paths)
    need(data['policy'] in ('native-first-1','native-first-2','native-first-3','native-first-4',*V.TYPED),'未知原生规则')
    need(data['step']==step and data['role']==role and data['inputs']==[F.ref(p) for p in paths],'输入或步骤已改变')
    with tempfile.TemporaryDirectory() as tmp:
        views={}
        if data['policy'] in V.TYPED:
            if data['errors']:raise ValueError('原生隔离或执行失败 '+str(data['errors'][0]['reason'])+' '+str(manifest))
            meta,views,invalid=V.inspect(paths,role,Path(tmp),role=='paper-audit' or role in DATA)
            need(not invalid and list(meta.values())==data['materials'],'用途、字段或运行材料被更改')
            jobs=_plan(role,paths,meta,views,modern=data["policy"] in V.MODERN,replay_legacy=data["policy"]!=V.POLICY)
            need(data['new_processes']==(0 if data.get('origin') else len(data['calls'])),'计划缺失或实际新进程数不一致')
        else:
            jobs=_plan(role,paths,modern=False,replay_legacy=True)
        need(len(jobs)==len(data['calls']) and data['status']==('executed' if jobs else 'not_applicable'),'计划缺失或运行失败 '+str(manifest))
        if data.get('origin') and data['policy'] in V.TYPED:
            need(data['runtime']==_runtime(),'复用环境已变')
            origin=_reuse_origin(data['origin'],data,jobs,cache,views)
            need(origin and origin['calls']==data['calls'],'复用的执行文件、依赖或证据已变')
            return data
        for i,(job,item) in enumerate(zip(jobs,data['calls'])):
            _verify_one(data,manifest,cache,i,job,item,views)
    return data

def _verify_one(data,manifest,cache,i,job,item,views,original=None):
    mode=data['policy']
    recent=mode in ('native-first-4',*V.TYPED)
    reviewed=mode in ('native-first-3','native-first-4',*V.TYPED)
    F.verify(item['record'])
    d=manifest.parent/f"{i+1:03}-{job['tool']}"
    need(Path(item['record']['path'])==d/'process.json','调用目录错配')
    info=C.load(d/'process.json')
    name=job['tool']
    if recent:
        need(info['diagnostics']==item['diagnostics']==Review.triage(name,d,info['status']),'诊断与日志不符')
    if mode in V.TYPED:
        need(item['outcome']==info['outcome']==V.outcome(name,info['exit'],info['status']),'子进程结果不符')
    cap,script,pin=resolve(name,cache)
    src=original or F.ref(job['path'])
    need(info['job']==dict(job,path=src['path']) and info['input']==src and info['script']==ref(script),'工具或材料已变')
    need(info['commit']==cap['commit'] and info['repository']==cap['repository']==item['repo'] and
         info['upstream']==pin['path'] and info['blob']==pin['blob'] and item['tool']==name,'仓库身份错配')
    need(info['pid']>0 and info['ended_ns']>=info['started_ns'] and info['cwd']==str(d),'缺进程记录')
    for f in info['files']+[info['prepared']]:
        need(Path(f['path']).resolve().is_relative_to(d) and ref(Path(f['path']))==f,'执行文件发生变化 '+f['path'])
    need({Path(r['path']) for r in info['files']} >= {d/'stdout.log',d/'stderr.log',d/'program'/script.name},'缺调用日志')
    need(C.blob((d/'program'/script.name).read_bytes())==pin['blob'],'实际执行程序非原版')
    for dep in cap['required_files']:
        rel=Path(dep['path'])
        if rel.suffix=='.py' and rel.parent==Path(pin['path']).parent:
            need(C.blob((d/'program'/rel.name).read_bytes())==dep['blob'],'程序依赖摘要不符')
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(job['path'])
        supplied=adapt(views.get(p,p),Path(tmp),name,mode=='native-first-1',reviewed,recent,replay_legacy=mode!=V.POLICY)
        for fn in ('review.json','scopes.json','manifest.json','running-digests.json'):
            need((Path(tmp)/fn).exists()==(d/fn).exists(),'审阅辅助文件已变化')
        for staged in Path(tmp).iterdir():
            need(ref(d/staged.name)['sha256']==ref(staged)['sha256'],'运行材料与输入或单元格不一致')
        need(info['prepared']==dict(path=str(d/supplied.name),sha256=ref(supplied)['sha256']),'运行材料与原始输入不匹配')
    cmd=command(name,d/'program'/script.name,Path(info['prepared']['path']),d,job['args'],recent)
    # Validate both copies before comparing command lines across equivalent installations.
    for key,bridge in [('worker',WORKER),('bridge',PREVIEW)]:
        if str(bridge) not in cmd:continue
        original=info.get(key,{})
        need(original.get('sha256')==ref(bridge)['sha256'],'桥接程序摘要已变')
        recorded=Path(original['path'])
        need(recorded.name==bridge.name and recorded.is_absolute() and not recorded.is_symlink()
             and ref(recorded)==original,'原桥接脚本已变')
        cmd[cmd.index(str(bridge))]=str(recorded)
    need(info['command']==cmd and info['status']==item['status']==evaluate(name,info['exit'],d,reviewed)!='failed','执行未通过 '+str(d))

def profile_records(start):
    """A current V4.6 receipt already ran exactly this profile on the protected view."""
    v=start['v4']
    ref0=v.get('native_first')
    if not ref0 or not v.get('native'):return None
    F.verify(ref0)
    if C.load(ref0['path']).get('policy') not in V.TYPED:return None
    r=verify(ref0,start['capability'],[x['path'] for x in start['inputs']],start['id'],v['cache'])
    done={}
    for call in r['calls']:
        if call['tool']!='tabular_profile':continue
        execution=C.load(call['record']['path'])
        done[execution['input']['path']]=execution
    records=[]
    for job in v['native']:
        info=done.get(job['input']['path'])
        need(info and info['input']==job['input'] and info['script']==job['tool'] and info['exit']==0,'执行时原生画像与计划或来源不一致')
        result=F.ref(Path(info['cwd'])/'stdout.log')
        import workflow
        workflow.validate_profile(result['path'])
        records.append(dict(job=job,command=info['command'],exit=0,result=result))
    return records

def attach(start,network=False):
    v=start['v4']
    paths=[r['path'] for r in start['inputs']]
    v['native_first']=dispatch(start['capability'],paths,Path(v['dir'])/'upstream-input',v['cache'],start['id'],network)
    return verify(v['native_first'],start['capability'],paths,start['id'],v['cache'])

def complete(start,outputs,current,previous=None):
    v=start['v4']
    role=start['capability']
    outputs=list(outputs)
    if (Path(v['dir'])/'run.json').is_file():
        outputs.extend(x['path'] for x in C.load(Path(v['dir'])/'run.json').get('assets',[]))
    outputs=list(dict.fromkeys(str(Path(x).resolve()) for x in outputs))
    paths=[r['path'] for r in start['inputs']]
    before=verify(v['native_first'],role,paths,start['id'],v['cache'])
    if not current:need(isinstance(previous,dict) and 'output' in previous,'缺完成时的原生执行记录')
    after=dispatch(role,outputs,Path(v['dir'])/('upstream-output-'+uuid.uuid4().hex),v['cache'],start['id'],reuse=v['native_first']) if current else previous['output']
    result=verify(after,role,outputs,start['id'],v['cache'])
    calls=before['calls']+result['calls']
    summary=dict(input=v['native_first'],output=after,count=len(calls),findings=sum(c['status']=='findings' for c in calls),
                 repositories=sorted(set(c['repo'] for c in calls)),scientific_validity_certified=False)
    if result['policy'] in V.TYPED:
        total=before.get('new_processes',len(before['calls']))+result['new_processes']
        summary.update(new_processes=total,reused_checks=len(calls)-total)
    return summary

def boundary(folder,paths,step,previous=None):
    """No peer sees another review or these preflight reports."""
    paths=sorted(set(Path(p).resolve() for p in paths))
    if previous is None:
        receipt=dispatch('paper-audit',paths,Path(folder)/uuid.uuid4().hex,step=step)
    else:receipt=previous
    verify(receipt,'paper-audit',paths,step)
    return receipt

def materials(root,modern=True):
    root=Path(root)
    if root.is_file():return [root]
    files=[]
    for p in root.rglob('*'):
        relative=p.relative_to(root)
        if any(k.startswith('.') or k in ('node_modules','__pycache__','archives') for k in relative.parts):continue
        if p.is_symlink() or not p.is_file() or not p.stat().st_size:continue
        if modern and p.suffix.lower() in ('.svg','.eps'):
            files.append(p);continue
        if p.suffix.lower() in ('.csv','.tsv','.png','.jpeg','.jpg','.tif','.tiff','.pdf','.docx','.bib','.md','.txt'):
            if (p.suffix.lower() in ('.txt','.md') and p.stem.lower() not in ('paper','manuscript','draft','article')):continue
            if p.suffix.lower()=='.docx':
                import zipfile
                if not zipfile.is_zipfile(p):continue
            files.append(p)
    return sorted(files)

def prepare(cache=CACHE,network=False):
    """Repair only missing approved scripts, never replace a modified dependency."""
    import urllib.request,tempfile
    cache=Path(cache).resolve()
    for item in PINS.values():
        cap=C.entry(INDEX,item['id'])
        root=cache/cap['id']/cap['commit']
        path=C.path_under(root,item['path'])
        if not path.exists() and network:
            req=urllib.request.Request('https://api.github.com/repos/'+cap['repository']+'/git/blobs/'+item['blob'],
                headers={'Accept':'application/vnd.github.raw+json','User-Agent':'research-native-45'})
            with urllib.request.urlopen(req,timeout=35) as response:data=response.read(4194305)
            need(len(data)<=4194304 and C.blob(data)==item['blob'],'下载来源不符')
            path.parent.mkdir(exist_ok=True,parents=True)
            with tempfile.NamedTemporaryFile(dir=path.parent) as stream:
                stream.write(data);stream.flush()
                os.link(stream.name,path)
    verified=[]
    for uid in sorted(set(TOOLS.values())):
        c=C.entry(INDEX,uid)
        C.prepare(c,cache,network)
    for tool in sorted(TOOLS):
        cap,p,pin=resolve(tool,cache)
        verified.append(dict(tool=tool,path=str(p),commit=cap['commit'],blob=pin['blob']))
    return dict(tools=verified,python=str(ENV if ENV.is_file() else sys.executable),executed=False)

def review_materials(stable,modern=True):
    """Check deliverables, not third-party references or a byte-equivalent reader copy."""
    files=[p for p in materials(stable,modern) if p.relative_to(stable).parts[0]!='sources']
    doc=stable/'paper.docx'
    txt=stable/'paper.txt'
    if doc in files and txt in files:
        require_same=A.extract(doc).splitlines()==A.extract(txt).splitlines()
        need(require_same,'Word 与朗读文本不一致，先从受审 Word 重新导出 paper.txt')
        files.remove(txt)
    return files

def check_titles(stable):
    """Compare explicit titles only. Separate author records never enter a blind seat."""
    doc=stable/'paper.docx'
    result={}
    if not doc.exists():return result
    norm=lambda s:' '.join(s.casefold().split())
    for name in ('Supporting_Information.docx','Author_information.docx'):
        for f in [stable/'support'/name,stable/name]:
            if not f.exists():continue
            lines=[s.strip() for s in A.extract(f).splitlines() if s.strip()]
            if len(lines)<2 or len(lines[1])<35:continue
            if norm(lines[0]) not in ('supporting information','original research / author information'):continue
            headline=next((x for x in A.extract(doc).splitlines() if x.strip()),'')
            need(norm(headline)==norm(lines[1]),'附件题名与主稿不一致 '+name+'，核对重新编号后的图表引用')
            result[str(f.relative_to(stable))]=ref(f)
    return result

def panel_boundary(root,previous=None):
    """Stage audit-only metadata outside the blind inputs. Always recheck its binding."""
    root=Path(root).resolve()
    stable=root/'editor/input'
    if previous and not previous.get('private_audit'):
        boundary(root/'.native',materials(stable,False),'blind-input',previous)
        return previous
    evidence=root/'.local-evidence'
    stage=root/'.native-materials'
    need(not evidence.is_symlink() and not stage.is_symlink(),'不接受外部审计链接')
    if previous is None or 'file_titles' in previous:metadata=Review.title_check(stable)
    if previous is None or 'title_check' in previous:titles=check_titles(stable)
    archives=check_supplements(stable)
    modern=previous is None or C.load(previous["private_audit"]["path"])["policy"] in V.MODERN
    files=review_materials(stable,modern)
    typed=previous is None or C.load(previous['private_audit']['path'])['policy'] in V.TYPED
    expected={}
    staged=[]
    for p in files:
        rel=p.relative_to(stable)
        name=rel.as_posix()
        staged.append(stage/rel)
        expected[name]=p
        if typed and p.suffix.lower() in V.TABLES|V.TEXTS|(V.GRAPHICS if modern else set()):
            label=name+'.native.json'
            contracts=[side for side in (evidence/label,stable/label) if side.exists()]
            need(len(contracts)<=1,'材料用途声明重复')
            if contracts:
                side=contracts[0]
                need(not side.is_symlink() and side.is_file() and side.resolve().is_relative_to(root),'材料用途声明越界')
                need(C.load(side).get('sha256')==ref(p)['sha256'],'字段声明不是本次材料')
                expected[label]=side
        if p.suffix.lower() in ('.md','.txt','.docx'):
            side=evidence/(name+'.review.json')
            if side.is_file():
                need(not side.is_symlink() and side.resolve().is_relative_to(evidence),'审阅材料越界')
                need(C.load(side)['sha256']==ref(p)['sha256'],'审阅说明不是本次稿件')
                expected[name+'.review.json']=side
    if evidence.exists():
        need(all(p.relative_to(evidence).as_posix() in expected and p.name.endswith(('.review.json','.native.json')) for p in evidence.rglob('*') if p.is_file()),'孤立的审阅材料')
    if not previous:
        stage.mkdir(mode=0o700,exist_ok=True)
        for name,p in expected.items():
            out=stage/name
            need(out.resolve().is_relative_to(stage),'原生检查目录越界')
            out.parent.mkdir(parents=True,exist_ok=True)
            if not out.exists():shutil.copyfile(p,out)
    need(not any(p.is_symlink() for p in stage.rglob('*')) and
         {p.relative_to(stage).as_posix():ref(p)['sha256'] for p in stage.rglob('*') if p.is_file()}==
         {k:ref(p)['sha256'] for k,p in expected.items()},'原生检查副本或审阅记录发生变化')
    receipt=boundary(root/'.native',staged,'blind-input',previous['private_audit'] if previous else None)
    result=dict(private_audit=receipt,archives=archives,policy='isolated-panel-1',checked=[str(p.relative_to(stable)) for p in files])
    if previous is None or 'file_titles' in previous:result['file_titles']=metadata
    if previous is None or 'title_check' in previous:result['title_check']=titles
    return result

def check_supplements(stable):
    """Verify a supplied root-level SHA256SUMS without extracting untrusted archives."""
    import zipfile
    result={}
    for f in sorted((stable/'support').glob('*.zip')):
        with zipfile.ZipFile(f) as z:
            names=z.namelist()
            if 'SHA256SUMS.txt' not in names:continue
            need(len(names)==len(set(names)),'附件压缩包有重名文件')
            need(z.getinfo('SHA256SUMS.txt').file_size<8*1024**2,'校验表过大')
            seen=set()
            for row in z.read('SHA256SUMS.txt').decode('utf-8-sig').splitlines():
                if not row.strip():continue
                m=re.fullmatch(r'([a-fA-F0-9]{64}) [ *](.+)',row)
                need(m,'无效的附件校验表')
                key=m[2].removeprefix('./')
                need(key in names and key not in seen and not key.startswith('/') and '..' not in Path(key).parts,'附件缺件或路径不安全 '+key)
                seen.add(key)
                with z.open(key) as stream:actual=hashlib.file_digest(stream,'sha256').hexdigest()
                need(actual==m[1].lower(),'附件哈希不符 '+key+'，请按匿名化后的文件重建副本清单')
            need(seen,'空附件校验表')
            result[f.name]=dict(checked=len(seen),unlisted=sorted(n for n in names if not n.endswith('/') and n not in seen and n!='SHA256SUMS.txt'))
    return result
