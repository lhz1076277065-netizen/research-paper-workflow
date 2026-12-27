"""An open research call. No preferred field, target, result or data source."""
import datetime
from pathlib import Path
import independent as I
import phase_control as P
import capabilities as C

def sources(roles):
    idx=C.load(C.index_path())
    refs={}
    for role in roles:
        route=idx['professional_routes'][role]
        for key in [route['primary']]+route.get('alternatives',[]):
            try:
                rec=C.prepare(C.entry(idx,key),Path.home()/'.codex/academic-research-source-cache',False)
                refs[role]=rec['entry']
                break
            except (ValueError,OSError):continue
        I.require(role in refs,'缺已核验来源 '+role)
    return refs

def frontier_prompt(day,goal):
    refs=sources(['research-intake','topic-novelty','literature-discovery','research-design'])
    return f"""你是独立科研选题负责人，基准日期 {day}。本次任务为 {goal}。在当前新项目自主开展选题、查新与小规模真实预实验。没有指定学科，不向用户提问，不查看目录之外的历史项目或以往研究。打开这些已固定的专业来源，采用适用要求并记录具体条款及用法：{refs}。不要递归调用总控或启动其他代理。
主动联网查当期国际学术动向，优先近12个月和近90天，和前12个月比较、区分预印本。至少3个实质不同问题（覆盖两个领域以上），每个都要比较真实需求、最强近邻、查新反证、数据许可与可得性、最小可证伪检验和适配期刊。能执行就直接用脚本与可复核公开输入验证，勿只写计划。可使用可复算的数学或公开数据研究。仅低风险、非敏感、无实验室操作的研究，不用个人数据或付费数据，不发布，不提交，不安装软件。只在本目录写入，输出小于100 MB。网络受限时提供 requests.json 作为公开检索请求列表，格式为 [{{"query":"英文检索词","purpose":"理由"}}]，不虚构来源或数据。尽量精简工具调用。
交付 frontier.md 和 candidates.json。后者为数组，每项包含 id（简短英文标识）、question、value、novelty、counterevidence、test、sources（公开原文URL数组）、pilot（本地已运行的结果文件相对路径，未运行留空）、venue、limits、scores（依次为创新、现实意义、国际前沿、可行性、发表匹配、故事，各0至5分）。用独立脚本和结果文件保存实际尝试，原样记录不支持或空结果。没有数据时不要捏造分数的科学含义。禁止把预实验当作确认性验证。最终仅报告真实完成情况。"""

def start(root,goal='从零自主开展一项研究，完成一篇有发表价值的论文',seconds=3600):
    root=Path(root).resolve()
    root.mkdir(parents=True,exist_ok=True)
    path=root/'autonomy.json'
    with P.locked(path):
        if path.exists():
            state=P.load(path)
        else:
            state=dict(goal=goal,created=I.time.time(),day=datetime.date.today().isoformat(),
                       stage='frontier',history=[],branches=[],version='4.6.2',status='active',interventions=0)
            P.save(path,state)
        I.require(state['status']=='active','项目被暂停或已收束')
    return I.child(root/'frontier',frontier_prompt(state['day'],state['goal']),seconds,stop=lambda:(root/'PAUSE').exists())
