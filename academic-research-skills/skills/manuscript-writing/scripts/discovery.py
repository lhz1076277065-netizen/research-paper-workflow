"""Evidence discovery is a required part of analysis, writing and review."""
from pathlib import Path
import json
import math
import re

import capabilities as C
import professional_flow as F
import scientific_story as Story
import research_router
import result_discovery

ROLES={'analysis-execution','robustness-reproducibility',Story.WRITING,Story.REVIEW}
GUIDE=Path(__file__).resolve().parents[1]/'references/discovery.md'
TABLES={'.csv','.tsv','.json','.jsonl'}
DOMAINS={
 'geotechnical':(r'slope.stability|geotech|边坡|岩土|factor.of.safety',[
 '多求解器标签的来源、单位、等号和参考选择会不会改变分类？与可靠度或传统对照的目标量有何差异？',
 '按地质、荷载、分布和破坏机制检查域外迁移。物理约束或混合模型的接入、失效测试和教学用途有什么证据？',
 '临界区间的误放与额外复核各用什么分母？区分物理诊断、模型约束和独立现场验证。']),
 'environment':(r'pm2[._]?5|pollut|air quality|emission|污染|排放|暴露',[
 '站点覆盖、缺测、季节与气象归一化如何影响空间或时间外推？',
 '浓度、暴露与归因不能混用。源清单变化与气象解释能否区分？']),
 'education':(r'education|classroom|curricul|students?|教育|教学|学生',[
 '学习者、班级、学校哪个是独立单位？基线、流失、实施条件和量表可比性如何处理？',
 '短期态度是否等于长期行为？与跨地区教育实证研究的竞争解释怎样比较？']),
 'prediction':(r'surrogate|machine.learning|predicti|calibrat|预测|机器学习|校准',[
 '按真实独立单元分离训练、校准与外部测试，检查信息泄漏、漂移、类别不平衡和误判成本。',
 '对照最强适用基线，比较阈值、分组表现、校准与不确定性。']),
 'causal':(r'causal|intervention|difference.in.differences|因果|干预',[
 '目标因果量、反事实、识别假设和不受干预解释是什么？核查选择、混杂、安慰剂和敏感性。']),
 'synthesis':(r'systematic review|meta.analysis|系统综述|荟萃分析',[
 '追溯检索与排除分母、重复样本、偏倚及异质性；单项研究能否左右综合结论？']),
 'qualitative':(r'interview|ethnograph|qualitative|田野|访谈|质性',[
 '样本选择、研究者位置、反例和编码链是否支持解释？哪些情境不能迁移？']),
}
SOFTWARE=r'softwarex|software (?:paper|metadata|availability|package|toolkit)|open.source (?:\w+ ){0,2}(?:package|software|library)|软件论文|软件包|软件元数据|开源工具'
FALLBACK=['根据研究对象核对最近邻方法或原始理论，给一个会推翻主要解释的条件及可观察证据。',
          '厘清材料来源、分析单位、选择机制与适用范围。写明具体领域和适用的专业标准。']


def require(ok,msg):
    if not ok:
        raise ValueError('发现复核 · '+msg)


def inventory(root, explicit=None):
    """Find local material without traversing unrelated projects or executing code."""
    candidates=[root]+[p for p in sorted(root.iterdir()) if p.is_dir() and not p.is_symlink()
                       and not p.name.startswith('.')][:80]
    markers=['pyproject.toml','setup.py','DESCRIPTION','Cargo.toml','package.json','Project.toml']
    repos=[p for p in candidates if any((p/m).is_file() for m in markers)]
    if explicit:
        repo=Path(explicit).resolve()
        require(repo.is_dir(),'仓库不存在')
        return repo
    return repos[0] if len(repos)==1 else None


def collect(root,repo,inputs):
    folders=[root,root/'results',root/'outputs',root/'data']
    if repo:
        folders.extend([repo/'data/sample',repo/'examples',repo/'results',repo/'outputs'])
    seen=set()
    for d in folders:
        if d.is_symlink() or not d.is_dir():
            continue
        for p in sorted(d.iterdir()):
            if p.is_symlink() or not p.is_file() or p.name.startswith('.') or not p.stat().st_size:
                continue
            if p.suffix.lower() not in TABLES or p.name in {'init.json','begin.json','work.json','package.json','package-lock.json'}:
                continue
            if p.resolve() in inputs or p.resolve() in seen:
                continue
            if len(seen)>=40:
                return
            if p.stat().st_size<=result_discovery.MAX_BYTES:
                # A redirected workflow begin response is operational metadata.
                # Keep explicit inputs and old, already bound receipts untouched.
                if p.suffix.lower()=='.json':
                    try:
                        obj=json.loads(p.read_bytes())
                    except (ValueError,RecursionError):
                        obj=None
                    if isinstance(obj,dict) and {'step','skill','role','source','revision','story_guide','boundary','required'}<=obj.keys():
                        continue
                seen.add(p.resolve())
                yield F.ref(p)


def setup(root,start,args):
    k=start['capability']
    if k not in ROLES or args.excerpt:
        return None
    repo=inventory(root,args.repository)
    paths=[Path(r['path']) for r in [start['task'],*start['inputs']]]
    material=[]
    for p in paths:
        if p.suffix.lower() in {'.md','.txt','.tex','.docx','.pdf','.rst'}:
            try:
                material.append(Story.read(p)[:50000])
            except (ValueError,KeyError,OSError):
                pass
    text=' '.join(material)[:200000]
    matched={field:questions for field,(pattern,questions) in DOMAINS.items() if re.search(pattern,text,re.I)}
    profile=research_router.route(C.load(args.profile)) if args.profile else {}
    for item in profile.get('profiles',[]):
        matched[item['id']]=item['obligations']
    software=bool(args.repository or args.software or re.search(SOFTWARE,text,re.I) or
                  'methods-software' in matched or (repo and (repo/'src').is_dir() and (repo/'tests').is_dir()))
    if software:
        matched['software']=['从固定版本重跑至少一个核心流程，独立复算数字，核对图表、依赖、失败样例与归档。']
    urls=list(dict.fromkeys(re.findall(r'https?://(?:github\.com/[\w.-]+/[\w.-]+|doi\.org/10\.5281/zenodo\.\d+)',text)))
    extras=list(collect(root,repo,set(paths)))
    cuts=list(args.cutoff or [])
    require(all(math.isfinite(t) for t in cuts),'阈值必须有限')
    methods=[]
    if repo and software:
        # Infer only explicit comparisons in source, never invent a cutoff.
        for p in sorted((repo/'src').glob('*/*.py'))[:100]:
            if p.is_symlink() or not p.resolve().is_relative_to(repo) or p.stat().st_size>512000:
                continue
            raw=p.read_text(errors='replace')
            matches=re.findall(r'(?:lower_bound\w*|y_true|published_fs|reference|prediction)[\x27"\] )]*(?:>=|<=|<|>)\s*(-?\d+(?:\.\d+)?)',raw)
            if matches:
                methods.append(F.ref(p))
                if not args.cutoff:
                    cuts.extend(float(x) for x in matches)
    spec=dict(guide=F.ref(GUIDE),repo=str(repo) if repo else None,software=software,
              questions=matched or {'specialist':FALLBACK},links=list(dict.fromkeys(x.rstrip('.') for x in urls))[:12],
              extra=extras,threshold_sources=methods,cutoffs=sorted(set(cuts)),
              mapping=C.load(args.columns) if args.columns else {},scope='exploratory')
    if args.columns:
        spec['mapping_ref']=F.ref(args.columns)
    return spec


def generate(start,additional=()):
    v=start['v4']
    spec=v['discovery']
    sources=start['inputs']+spec['extra']+list(additional)
    seen=set()
    findings=[]
    for ref in sources:
        p=Path(ref['path'])
        if p in seen or p.suffix.lower() not in TABLES:
            continue
        seen.add(p)
        for part in result_discovery.scan(p,spec['cutoffs'],spec['mapping']):
            findings.append(dict(path=str(p),**part))
    for i,row in enumerate(findings):
        for j,event in enumerate(row.get('findings',[])):
            event['id']=f'{i+1}.{j+1}'
    return dict(step=start['id'],version='4.2.0',questions=spec['questions'],software=spec['software'],
                availability=spec['availability'],repository=spec['repo'],links=spec['links'],cutoffs=spec['cutoffs'],
                exploratory=True,automated_scope='有限行表筛查，未覆盖项由 Agent 另行检验',
                tables=findings,guide=spec['guide']['path'])


def create(start,template):
    v=start['v4']
    spec=v.get('discovery')
    if not spec:
        return {}
    folder=Path(v['dir'])
    data=generate(start)
    F.save_new(folder/'discovery.json',data)
    spec['report']=F.ref(folder/'discovery.json')
    template['discovery']=dict(decision='',primary='',alternative='',test='',outcome='',limit='',
                               evidence={'path':'','quote':''},addressed={},specialist={k:'' for k in spec['questions']})
    if spec['software']:
        template['discovery']['software']=dict(availability='',archive='',reproduction='',figure_check='',failure_case='')
    return dict(discovery=spec['report']['path'],discovery_guide=str(GUIDE),fields=list(spec['questions']),
                software=spec['software'],repository=spec['repo'],read_before_work=True,
                candidates=sum(len(t.get('findings',[])) for t in data['tables']))


def refresh(start,refs,folder):
    if not start['v4'].get('discovery'):
        return None
    path=folder/'discovery.json'
    F.save_new(path,generate(start,refs))
    return F.ref(path)


def check_text(value,key):
    require(isinstance(value,str) and len(value.strip())>=8,'缺具体说明 '+key)
    return value.strip()


def verify(start,outputs,work):
    v=start['v4']
    spec=v.get('discovery')
    if not spec:
        return None
    for ref in [spec['guide'],spec['report'],*spec['extra'],*spec['threshold_sources']]:
        F.verify(ref)
    if 'mapping_ref' in spec:
        F.verify(spec['mapping_ref'])
    folder=Path(v['dir'])
    record=spec['report']
    allowed={r['path'] for r in start['inputs']+spec['extra']}
    if v['execution']:
        run=C.load(folder/'run.json')
        record=run['discovery']
        F.verify(record)
        allowed.update(r['path'] for r in run['outputs'])
    data=C.load(record['path'])
    require(data['step']==start['id'],'发现报告与当前任务不符')
    answer=work.get('discovery')
    require(isinstance(answer,dict),'需读 discovery.json 并比较解释')
    require(answer.get('decision') in ('retain','narrow','inconclusive'),'需保留、收窄或报告无法判别')
    replies=[check_text(answer.get(k),k) for k in ('primary','alternative','test','outcome','limit')]
    require(len(set(replies))==5,'不同解释与检验不可重复')
    fields=answer.get('specialist')
    require(isinstance(fields,dict) and set(fields)==set(spec['questions']),'逐领域检查')
    for field,value in fields.items():
        check_text(value,field)
    events={e['id']:e for t in data['tables'] for e in t.get('findings',[])}
    addressed=answer.get('addressed',{})
    require(isinstance(addressed,dict) and set(addressed)==set(events),'逐个说明候选的取舍 '+str(list(events)))
    for eid,reason in addressed.items():
        check_text(reason,eid)
    proof=answer.get('evidence')
    require(isinstance(proof,dict),'缺发现依据')
    software=None
    if spec['software']:
        import software_evidence
        software=software_evidence.verify(start,answer.get('software'),work.get('story',{}).get('verdict'))
        allowed.update(x['path'] for x in software.get('outputs',[]))
    path=Story.bound(proof.get('path'),allowed,'发现依据')
    Story.quote(proof.get('quote'),Story.read(path),'发现依据')
    return dict(report=record,decision=answer['decision'],fields=list(fields),reviewed=len(events),
                software=software,semantic_check=False)
