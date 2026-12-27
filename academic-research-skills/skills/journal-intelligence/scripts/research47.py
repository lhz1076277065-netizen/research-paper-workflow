"""Evidence checks on each side of research. No model, network or publication calls."""
from pathlib import Path
import json
import re
import shlex

import continuity47 as continuity
import independent as I
from independent import require
import phase_control as P
import research_router
import science46
import source_audit


def instructions():
    assets=research_router.catalog_path()
    return f"""
每个候选另含 screen 对象。按 {assets} 选 profile，用 coverage 数组依次说明每条 obligations 的实际处理方法。
无适配类型填自定义 profile，standard 为核实后的方法来源 URL，coverage 写具体约束。nearest 必须是 sources 中的最近邻原文网址。
delta、rival、decision 分别写增量、最强替代解释、继续或转向理由。kind 填 quantitative（含混合）或 qualitative。
plan 对象含 claim、unit、independence、baseline、falsifier，各写不同的具体判据。凡可试验的方向须在当前目录直接运行 python3 独立脚本.py，
将相对脚本路径填入 screen.script，pilot 填真实 UTF-8 结果相对路径，screen.observed 填能唯一定位的原文片段。
无可行材料则在 screen.attempts 逐项说明至少两种不同尝试及失败依据，不得进入正式试验。先攻克高价值缺口，保留反例或零结果。"""


def executed(receipt,script):
    """Check successful direct invocations. Mentioning a script in output is insufficient."""
    path=Path(receipt['log'])
    require(I.sha(path)==receipt['log_sha'],'执行记录发生变化')
    with path.open() as stream:
        for line in stream:
            if not line.strip().startswith('{'):continue
            item=json.loads(line).get('item') or {}
            if item.get('type')!='command_execution' or item.get('exit_code')!=0:continue
            try:
                argv=shlex.split(item['command'])
                if argv and Path(argv[0]).name in ('sh','bash','zsh') and len(argv)==3 and argv[1].endswith('c'):
                    argv=shlex.split(argv[2])
            except ValueError:continue
            if not argv or not re.fullmatch(r'python(?:3(?:\.\d+)?)?',Path(argv[0]).name):continue
            args=argv[1:]
            while args and args[0] in ('-B','-u','-I','-s'):args.pop(0)
            if args and Path(args[0])==Path(script) and not any(
                    re.search(r'[;&|\n<>]',arg) for arg in args):
                return True
    return False


def details(row):
    x=row.get('screen')
    require(isinstance(x,dict) and x.get('nearest') in row['sources'],'缺最近邻原文')
    criteria=[x.get(k) for k in ('delta','rival','decision')]
    require(all(isinstance(v,str) and len(v.strip())>=8 for v in criteria)
            and len(set(criteria))==3,'需增量、替代解释与取舍依据')
    require(x.get('kind') in ('quantitative','qualitative'),'缺研究类型')
    science46.validate_plan(x.get('plan'))
    profile=x['profile']
    require(isinstance(profile,str) and profile.strip(),'缺学科适配说明')
    routed=research_router.route(dict(operation='plan',research_context=dict(study_types=[profile])))
    obligations=routed['profiles'][0]['obligations'] if routed['profiles'] else []
    require(obligations or x.get('standard') in row['sources'],'补核自定义方法来源')
    coverage=x.get('coverage')
    require(isinstance(coverage,list) and coverage and all(isinstance(v,str) and len(v.strip())>=8 for v in coverage)
            and (not obligations or len(coverage)==len(obligations)) and len(coverage)==len(set(coverage)),
            '逐条说明适用方法与判据')
    return x


def screen(folder,rows,receipt):
    viable=[]
    for row in rows:
        x=details(row)
        if not row.get('pilot'):
            a=x.get('attempts')
            require(isinstance(a,list) and all(isinstance(y,str) and len(y.strip())>=8 for y in a)
                    and len(set(a))>=2,'缺少可核对的替代来源和失败依据')
            continue
        trial=continuity.local(folder,row['pilot'])
        script=continuity.local(folder,x['script'])
        observed=x.get('observed')
        require(script.suffix=='.py' and trial!=script and trial!=folder/'candidates.json'
                and trial.stat().st_size<=8*1024**2 and I.sha(trial)==row['pilot_hash']
                and isinstance(observed,str) and len(observed.strip())>=5
                and trial.read_text().count(observed)==1 and executed(receipt,x['script']),
                '预实验缺可定位的实际结果或成功命令')
        row['script_hash']=I.sha(script)
        viable.append(row)
    return viable


def rank(root,state,folder,rows,receipt):
    eligible=screen(folder,rows,receipt)
    P.save(root/'ranking.json',rows)
    state.update(frontier=str(folder),frontier_receipt=receipt,candidates=eligible,
                 screening=dict(ranking=I.sha(root/'ranking.json'),files={'candidates.json':I.sha(folder/'candidates.json')},
                                excluded=[x['id'] for x in rows if x not in eligible]))
    if not eligible:
        state.update(status='evidence_exhausted',last_error='无可复核的预实验，保留失败记录')


def frozen(root,state,choice):
    folder=Path(state['frontier']).resolve()
    record=state.get('screening')
    require(record and folder.is_relative_to(root) and I.sha(root/'ranking.json')==record['ranking']
            and I.sha(folder/'candidates.json')==record['files']['candidates.json'],'缺设计预审或候选证据已变')
    ranked=P.load(root/'ranking.json')
    require([r for r in ranked if r.get('pilot')]==state['candidates'] and choice in ranked,'候选排序或计划已变')
    x=details(choice)
    for path,key in [(choice['pilot'],'pilot_hash'),(x['script'],'script_hash')]:
        require(I.sha(continuity.local(folder,path))==choice[key],'预实验文件已变')
    require(executed(state['frontier_receipt'],x['script']),'预实验执行记录失效')
    return x


def validate_choice(choice,plan):
    x=choice['screen']
    require(plan.get('candidate')==choice['id'] and plan.get('kind')==x['kind']
            and plan.get('science')==x['plan'],'分析偏离预审设计，保留探索结果并单独重核')


def compare(folder,spec):
    import panel
    folder=Path(folder).resolve()
    kind=P.load(folder/'venue.json').get('study_kind','quantitative')
    return consistency(folder,spec,panel.manifest(folder),kind)


def consistency(folder,spec,files,kind):
    """Re-read declared passages and the complete bound file set without saving their text."""
    require(spec.get('files')==files and files.get('paper.docx'),'材料清单与冻结版有差异')
    require(spec.get('kind')==kind and kind in ('quantitative','qualitative'),'核查类型不一致')
    texts={}
    paths={}
    for name,expected in files.items():
        path=continuity.local(folder,name)
        require(I.sha(path)==expected,'材料变更 '+name)
        paths[name]=path
    def anchor(a):
        name=a['file']
        excerpt=a['quote']
        require(name in paths and isinstance(excerpt,str) and len(excerpt.strip())>=5,'定位片段或材料缺失 '+name)
        if name not in texts:texts[name]=source_audit.extract(paths[name])
        require(texts[name].count(excerpt)==1,'原文缺失或位置不唯一 '+name)
        return dict(file=name,offset=texts[name].index(excerpt),sha256=continuity.digest(excerpt))
    checks={}
    require(spec.get('claims'),'缺主张对照')
    for row in spec['claims']:
        key=row['id']
        require(isinstance(key,str) and key.strip() and key not in checks,'主张编号重复或缺失')
        source=row['source']
        mentions=row['mentions']
        require(source['file']!='paper.docx' and source['file']!='paper.txt'
                and any(m['file']=='paper.docx' for m in mentions),'缺独立来源或 Word 位置 '+key)
        token=row['value']
        require(isinstance(token,str) and token.strip(),'缺原值 '+key)
        if kind=='quantitative':
            require(re.fullmatch(r'[+\-−]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?%?',token),'需精确数值 '+key)
            pattern=r'(?<![\d.+\-−eE])'+re.escape(token)+r'(?![\d%]|\.\d|[eE][+-]?\d)'
        else:
            require(len(token.strip())>=4,'需来源对应的原文短语 '+key)
            pattern=re.escape(token)
        checked=[]
        for a in [source,*mentions]:
            loc=anchor(a)
            require(len(re.findall(pattern,a['quote']))==1,'主张值不一致或不唯一 '+key+' '+a['file'])
            checked.append(loc)
        checks[key]=checked
    parts=spec.get('sections',{})
    require({'title','abstract','body'}<=set(parts),'缺标题、摘要或正文核对')
    anchors={}
    for k,v in parts.items():
        require(v['file']=='paper.docx','需 Word 中的实际位置')
        anchors[k]=anchor(v)
    require(len({a['offset'] for a in anchors.values()})==len(parts),'标题、摘要、正文需分别核对')
    return dict(bound=continuity.digest(files),checks=checks,sections=anchors,manifest=continuity.digest(spec),
                semantic_review_required=True,publication_authorized=False)
