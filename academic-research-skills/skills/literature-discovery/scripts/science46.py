"""V4.6 evidence gates. These tests limit claim scope, never certify scientific merit."""
from __future__ import annotations

import hashlib
import json
import math
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath

from artifact_io import digest

DESIGN = "research-design"
ROBUST = "robustness-reproducibility"
WRITING = "manuscript-writing"
SURFACES = {WRITING, "manuscript-review", "final-expression", "submission-packaging"}
LEVELS = {"raw_reconstruction", "derived_recheck", "archived_replay", "independent_generation"}
PLAN = ("claim", "unit", "independence", "baseline", "falsifier")
CAVEATS = {"overlap", "shared_calendar", "proxy", "mixed_methods", "related_actions",
           "simulation", "exploratory", "no_external_test", "negative_transfer"}
TEXT = {".docx", ".txt", ".md", ".markdown", ".tex", ".rst", ".html"}


def _require(ok, why):
    if not ok:
        raise ValueError("科学反证检查 · " + why)


def _label(s, name):
    _require(isinstance(s, str) and len(s.strip()) >= 2 and
             s.lower().strip() not in {"none", "n/a", "tbd", "unknown", "未填", "待填"}, "缺少 " + name)
    return " ".join(s.split())


def _num(x):
    _require(type(x) in (float, int) and abs(x) <= 1.7976931348623157e308, "数值必须有限")
    return float(x)


def section_role(title):
    """Conservative heading aliases. Actual quotes must still be inside their section."""
    t = " ".join(title.lower().replace("-", " ").split())
    roles = set()
    if re.search(r"\b(?:methods?|methodology|materials and methods|research design|experimental "
                 r"(?:design|setup|protocol)|data (?:and analysis|collection)|study design|"
                 r"(?:recordings?|measurements?|data acquisition) and (?:[a-z]+ ){0,3}experiments?|experimental procedures)\b|方法|试验设计|实验设置|实验设计|数据采集", t):
        roles.add("methods")
    if re.search(r"\b(?:results?|findings|empirical evidence|experimental outcomes)\b|结果|实证发现", t):
        roles.add("results")
    if re.search(r"\b(?:conclusions?|concluding remarks|discussion|implications)\b|结论|讨论", t):
        roles.add("conclusion")
    if re.search(r"^(?:[\d .]+)?(?:references|acknowledg[e]?ments|introduction|background)\b|参考文献|致谢", t):
        roles.add("other")
    return roles


def overlap(partitions):
    """Count IDs shared across sets, once per ID. Repeats inside a set are not leakage."""
    _require(isinstance(partitions, dict) and len(partitions) >= 2, "分组须含至少两个集合")
    seen, mixed = set(), set()
    for name, ids in partitions.items():
        _label(name, "分组名")
        _require(isinstance(ids, list) and ids and
                 all(type(x) in (int, str) and str(x).strip() for x in ids), "分组必须有原始单位 ID")
        group = {str(x).strip() for x in ids}
        mixed |= group & seen
        seen |= group
    return dict(unique=len(seen), shared=len(mixed))


def solution_ok(coefficients, matrix, targets, max_relative_error, absolute_tolerance=0, reference=None):
    """Recompute residuals, accepting alternate feasible solutions rather than matching bytes."""
    rel, tol = _num(max_relative_error), _num(absolute_tolerance)
    _require(0 <= rel < 1 and tol >= 0, "给出有效的相对与绝对容差")
    _require(isinstance(coefficients, list) and coefficients and isinstance(matrix, list)
             and matrix and isinstance(targets, list) and len(matrix) == len(targets), "约束与目标大小不一致")
    c = list(map(_num, coefficients))
    if reference is not None:
        _require(isinstance(reference, list) and len(reference) == len(c), "参考系数长度不匹配")
        if any(abs(x - _num(y)) > rel * abs(_num(y)) + tol for x, y in zip(c, reference)):
            return False
    for row, target in zip(matrix, targets):
        _require(isinstance(row, list) and len(row) == len(c), "系数维数不一致")
        t = _num(target)
        try:
            y = math.fsum(_num(_num(x) * w) for x, w in zip(row, c))
        except OverflowError as exc:
            raise ValueError("约束计算超出可用数值范围") from exc
        if abs(y - t) > max(tol, rel * abs(t)):
            return False
    return True


def bundle_receipt(path):
    """Read all member bytes. Do not execute code or extract untrusted archives to disk."""
    p = Path(path)
    before = digest(p)
    members = {}
    with zipfile.ZipFile(p) as z:
        for m in z.infolist():
            name = PurePosixPath(m.filename.replace("\\", "/"))
            _require(not name.is_absolute() and ".." not in name.parts and
                     not re.match(r"^[A-Za-z]:", str(name)) and not stat.S_ISLNK(m.external_attr >> 16),
                     "压缩包路径或链接不安全")
            if m.is_dir():
                continue
            _require(str(name) not in members, "压缩包文件重名")
            h = hashlib.sha256()
            with z.open(m) as f:
                for b in iter(lambda: f.read(1048576), b""):
                    h.update(b)
            members[str(name)] = h.hexdigest()
    _require(members and digest(p) == before, "归档为空或检查期间已改动")
    return dict(sha256=before, members=members)


def verify_bundle(path, receipt, required=()):
    current = bundle_receipt(path)
    _require(current == receipt, "复算包与回执不一致，请在空目录重验后重建回执")
    _require(set(required) <= current["members"].keys(), "归档缺少指定原始数据、脚本或依赖")
    return current


def compare(variants, direction):
    """All variants share the declared metric. A tie also defeats strict superiority."""
    _require(direction in ("higher", "lower"), "指定指标方向 higher 或 lower")
    _require(isinstance(variants, list) and len(variants) >= 2, "须有主设定及能挑战主结论的替代设定")
    gains = {}
    for v in variants:
        _require(isinstance(v, dict), "替代设定格式错误")
        key = _label(v.get("label"), "设定名")
        _require(key not in gains, "替代设定名重复")
        gains[key] = _num((_num(v.get("estimate")) - _num(v.get("baseline"))) *
                          (1 if direction == "higher" else -1))
    lo, hi = min(gains.values()), max(gains.values())
    return dict(gains=gains, reversal=lo < 0 < hi, baseline_not_beaten=lo <= 0)


def evaluate(evidence):
    """Compare experimental alternatives and recompute positive/negative numerical controls."""
    _require(isinstance(evidence, dict) and evidence.get("schema") == "science-results-1",
             "结果缺少 science-results-1 版本")
    level = evidence.get("level")
    _require(level in LEVELS, "需区分从原始数据重建、派生复核、输出回放和独立重新生成")
    comp = compare(evidence.get("variants"), evidence.get("direction"))
    risks = evidence.get("limitations")
    _require(isinstance(risks, list) and all(isinstance(x, str) and x in CAVEATS for x in risks),
             "limitations 需要受支持的限制类型")
    risks = set(risks)
    if evidence.get("partitions") is not None:
        comp["overlap"] = overlap(evidence["partitions"])
        if comp["overlap"]["shared"]:
            risks.add("overlap")
    else:
        _require(len(_label(evidence.get("single_cohort"), "无分割设计的单位和依赖说明")) >= 8,
                 "无分割设计需交代同一批样本的依赖性")
        risks.add("no_external_test")
    if comp["reversal"]:
        risks.add("reversal")
    if comp["baseline_not_beaten"]:
        risks.add("baseline_not_beaten")
    if level == "archived_replay":
        risks.add("archived_replay")
    control = evidence.get("control")
    _require(isinstance(control, dict), "需独立复算对照及应失败的反例")
    expected, bad, tol = (_num(control.get(k)) for k in ("expected", "invalid", "tolerance"))
    first = _num(evidence["variants"][0]["estimate"])
    _require(0 <= tol and abs(first - expected) <= tol < abs(bad - expected),
             "主值复算不符或未能拒绝负对照")
    if "optimization" in evidence:
        opt = evidence["optimization"]
        _require(isinstance(opt, dict) and isinstance(opt.get("coefficients"), list), "缺少优化约束")
        kwargs = dict(matrix=opt.get("matrix"), targets=opt.get("targets"),
                      max_relative_error=opt.get("max_relative_error"),
                      absolute_tolerance=opt.get("absolute_tolerance", 0), reference=opt.get("reference"))
        _require(solution_ok(opt["coefficients"], **kwargs), "求解结果违反原约束")
        _require(not solution_ok(opt.get("invalid_coefficients"), **kwargs), "不可行对照竟能通过")
        comp["checked_constraints"] = len(opt["targets"])
    return dict(comp, level=level, limitations=sorted(risks), scientific_validity_certified=False)


# Flag high-risk language for revision. Patterns are intentionally an aid to review,
# not a substitute for a domain reader. A negation in another sentence cannot exempt it.
_RULES = (
    ({"baseline_not_beaten", "negative_transfer", "reversal"},
     r"(?:universally|always|invariably|consistently) (?:outperform|improve|better|superior|beneficial)|"
     r"(?:outperform\w*|improv\w*|superior) (?:\w+ ){0,4}(?:in|across|under|over) (?:all|every)|"
     r"(?:普遍|始终|稳健地|总是|所有.{0,8}均)(?:优于|胜过|提高|提升|获益|增益)|在所有.{0,12}均?优于"),
    ({"overlap", "shared_calendar", "no_external_test"},
     r"independent(?:ly)? (?:external |test |validation )?(?:samples?|replicat\w*|validation|datasets?|networks?|cohorts?|trials?)\b|"
     r"(?:non.overlapping|fully disjoint) (?:samples?|sets?|datasets?)|独立(?:外部)?(?:样本|重复|验证|网络|数据集)"),
    ({"related_actions", "overlap"},
     r"(?:generaliz\w* to |tested on )?(?:new|unseen|novel) (?:actions|motions|trajectories)|全新动作|未见动作|新动作泛化"),
    ({"proxy", "mixed_methods"},
     r"(?:direct|same[ -]method|like.for.like|independent) (?:external )?(?:validation|replication|verification)|"
     r"directly validat\w*|同法验证|直接(?:外部)?验证|(?:同质|可比)的?外部验证"),
    ({"simulation", "negative_transfer"},
     r"(?:successful(?:ly)?|ready for|validated in|demonstrate[ds]?) (?:deployment (?:on|in) |deployed (?:on|in) )?(?:real[- ]world|real robot|physical robot)|"
     r"real[- ]world deployment|真实(?:机器人|环境)?部署(?:成功)?|可直接部署"),
    ({"archived_replay"},
     r"(?:we |本研究)(?:independently |重新)?(?:trained (?:new |our |the )?(?:language models?|models?|LLMs?)|retrained|generated new (?:responses|outputs)|训练|生成了新回答)|重训(?:了)?模型"),
)
_NEGATED = re.compile(r"\b(?:no|not|never|without|cannot|preclud(?:e|es|ed)|neither|rather than|doesn't|don't|can't)\b|不能|未能|尚未|无法|不构成|不等于|并非|没有|不支持|不保证|未验证", re.I)


def scan_text(text, limitations):
    flags = set(limitations)
    issues = []
    for clause in re.split(r"[。！？!?;；\n]|(?<!\d)\.(?:\s+|$)|\b(?:but|however|yet)\b|但是|然而", text, flags=re.I):
        for applicable, pattern in _RULES:
            if not flags.intersection(applicable):
                continue
            for m in re.finditer(pattern, clause, flags=re.I):
                prefix = clause[max(0, m.start()-140):m.start()]
                suffix = clause[m.end():].strip()
                if re.match(r"would (?:need|require)\b", suffix, flags=re.I):
                    continue
                # A literature comparison is not a claim about this study's own validation.
                if (re.match(r"^\[\d[0-9, –-]*\]", suffix)
                        and re.search(r"\b(?:yielded|reported|found|obtained)\b", clause, re.I)
                        and not re.search(r"\b(?:our|we|this study)\b", clause, re.I)):
                    continue
                if _NEGATED.search(prefix):
                    continue
                issues.append({"claim": m.group(0), "conflicts": sorted(flags.intersection(applicable))})
    return issues


def example():
    return dict(schema="science-results-1", level="derived_recheck", direction="higher",
                variants=[dict(label="primary", estimate=12, baseline=10),
                          dict(label="alternative", estimate=8, baseline=10)],
                limitations=["exploratory"], partitions={"train": [1, 2], "test": [2, 3]},
                control={"expected": 12, "invalid": 0, "tolerance": .01})


def _load(path):
    with Path(path).open(encoding="utf-8-sig") as f:
        return json.load(f)


def _upstream(start):
    """Traverse immutable parent references only, never the most recently written directory."""
    todo = list(start["v4"].get("parents", []))
    visited = set()
    found = {}
    while todo:
        ref = todo.pop()
        if ref["path"] in visited:
            continue
        visited.add(ref["path"])
        _require(digest(ref["path"]) == ref["sha256"], "上游回执已变化")
        record = _load(ref["path"])
        k = record["capability"]
        if "science" in record:
            _require(k not in found or record["science"] == found[k], "多个上游科研记录冲突")
            checked = record["science"]
            if checked.get("result"):
                result = checked["result"]
                _require(digest(result["path"]) == result["sha256"], "反证结果已变更，须重算")
            for archive, expected in checked.get("archives", {}).items():
                _require(digest(archive) == expected, "上游复算包已变更，须重验")
            found[k] = checked
        if k in {DESIGN, ROBUST}:
            continue
        begin = Path(ref["path"]).with_name("begin.json")
        if begin.is_file():
            parent = _load(begin)
            _require(parent["id"] == record["step_id"], "上游步骤错配")
            todo.extend(parent["v4"].get("parents", []))
    return found


def attach_template(start, template, force=False):
    k = start["capability"]
    if k not in SURFACES | {DESIGN, ROBUST} or start.get("purpose") == "diagnostic":
        return
    v = start["v4"]
    phase = _load(start["phase"]["path"])
    full = phase["scope"] == "full"
    inherited = _upstream(start) if k in SURFACES | {ROBUST} else {}
    replay = inherited.get(ROBUST)
    if replay and not replay.get("evaluated"):
        replay = None
    plan = inherited.get(DESIGN, {}).get("plan")
    strict = bool(force or full or replay or (k == ROBUST and plan))
    v["science46"] = dict(strict=strict, full=full)
    if full and k in SURFACES:
        _require(replay and replay.get("evaluated"), "须先完成实证反证或非数值替代解释审查，再写作或包装")
    if not strict:
        return
    if k == DESIGN:
        template["science"] = dict(plan=dict.fromkeys(PLAN, ""), design_file="")
    elif k == ROBUST:
        if full:
            _require(plan, "复算前须先完成研究设计中的五项反证计划")
        template["science"] = dict(plan=plan or dict.fromkeys(PLAN, ""), results="",
                                   source_quote="", archives={})
    else:
        template["science"] = dict(boundary="", decision="", archives={})
        if not replay:
            template["science"]["results"] = ""


def _bound(value, allowed, label):
    _require(isinstance(value, str) and value and str(Path(value).resolve()) in allowed,
             label + "须来自该步骤登记的输入或产物")
    return str(Path(value).resolve())


def _archives(science, materials):
    archives = {p for p in materials if Path(p).suffix.lower() == ".zip"}
    data = science.get("archives", {})
    _require(isinstance(data, dict) and set(data) == archives, "按每个 ZIP 绝对路径登记独立包回执")
    return {p: verify_bundle(p, data[p])["sha256"] for p in sorted(archives)}


def validate_plan(plan):
    _require(isinstance(plan, dict) and set(plan) == set(PLAN), "需主张、单位、独立性、简单基线和反证条件")
    out = {k: _label(plan.get(k), k) for k in PLAN}
    _require(len(set(out.values())) == len(PLAN) and all(len(out[k]) >= 8 for k in
             ("claim", "independence", "falsifier")), "写清具体、互相不同且可推翻的设计条件")
    return out



def qualitative(reasons):
    _require(isinstance(reasons, dict) and reasons.get("schema") == "science-qualitative-1",
             "非数值研究须给出竞争解释和反例")
    passages = [_label(reasons.get(k), k) for k in ("explanation", "rival", "counterexample", "limit")]
    _require(len(set(passages)) == 4 and all(len(x) >= 8 for x in passages), "非数值反证证据缺失")
    return dict(level="qualitative", limitations=["no_external_test"], scientific_validity_certified=False)

def _evaluation(start, outputs, inputs, science):
    import scientific_story as story
    v = start["v4"]
    plan = validate_plan(science.get("plan"))
    design_plan = _upstream(start).get(DESIGN, {}).get("plan")
    _require(not design_plan or design_plan == plan, "试验改变了设计，须修订上游计划")
    result = _bound(science.get("results"), outputs, "复核输出")
    source = _label(science.get("source_quote"), "既有结果依据的连续原文")
    _require(len(source) >= 8 and any(source in story.read(p) for p in inputs
             if Path(p).suffix.lower() in TEXT | {".json", ".tsv", ".csv"} and
             Path(p).stat().st_size <= 32 * 1024 * 1024), "反证必须绑定上游材料，不能自证")
    if v.get("execution"):
        run = _load(Path(v["dir"]) / "run.json")
        _require(run["step"] == start["id"] and run["check"]["passed"] is True and
                 any(r["path"] == result and r["sha256"] == digest(result) for r in run["outputs"]),
                 "须用 run 产出并独立复核该结果文件")
        verdict = evaluate(_load(result))
    else:
        _require(v.get("profile"), "仅登记的非数值研究可以采用替代解释核对")
        verdict = qualitative(_load(result))
    return dict(plan=plan, result=dict(path=result, sha256=digest(result)),
                archives=_archives(science, inputs | outputs), evaluated=True, **verdict)


def check(start, outputs, work):
    """Called at finish and at re-verification. Legacy receipts retain their original shape."""
    import scientific_story as story
    v = start["v4"]
    gate = v.get("science46")
    if gate is None:
        return None
    k = start["capability"]
    products = {str(Path(p).resolve()) for p in outputs}
    inputs = {p["path"] for p in start["inputs"]}
    strict = gate["strict"]
    science = work.get("science", {})
    _require(isinstance(science, dict), "science 须为对象")
    if k in {DESIGN, ROBUST} and not strict:
        return dict(evaluated=False, scope="focused", scientific_validity_certified=False)
    if k == DESIGN:
        plan = validate_plan(science.get("plan"))
        source = _bound(science.get("design_file"), products, "研究设计文件")
        body = story.read(source)
        _require(all(q in body for q in plan.values()), "五项计划须能在实际设计文件逐项定位")
        return dict(plan=plan, source=digest(source), scientific_validity_certified=False)
    if k == ROBUST:
        return _evaluation(start, products, inputs, science)
    if k not in SURFACES:
        return None
    replay = _upstream(start).get(ROBUST)
    if replay and not replay.get("evaluated"):
        replay = None
    if strict and not replay:
        result = _bound(science.get("results"), inputs, "反证输入")
        replay = dict(evaluate(_load(result)), result=dict(path=result, sha256=digest(result)))
    restrictions = replay["limitations"] if strict else ["baseline_not_beaten"]
    story_data = work.get("story", {})
    manuscript = story_data.get("manuscript")
    docs = set(products if k != "manuscript-review" else [])
    if manuscript:
        docs.add(_bound(manuscript, products | inputs, "受审稿件"))
    if k == "submission-packaging":
        docs |= inputs
    docs = {p for p in docs if Path(p).suffix.lower() in TEXT}
    conflicts = []
    for p in sorted(docs):
        conflicts.extend(dict(x, path=p) for x in scan_text(story.read(p), restrictions))
    revision = k == "manuscript-review" and story_data.get("verdict") == "revise"
    _require(not conflicts or revision, "出现与证据冲突的断言，须收窄或送回复核 " + str(conflicts[:3]))
    out = dict(evaluated=strict, limitations=restrictions if strict else [], conflicts=conflicts,
               scope="linked" if strict else "focused_screen_only", scientific_validity_certified=False)
    if strict:
        out.update(archives=_archives(science, products | inputs), level=replay["level"],
                   result=replay["result"])
        if not revision:
            decision = science.get("decision")
            _require(decision in ("bounded", "withdraw", "supported") and
                     not (restrictions and decision == "supported"), "存在反例或限制，须 bounded 或 withdraw")
            body = story.read(manuscript) if manuscript else " ".join(story.read(p) for p in sorted(docs))
            boundary = story.quote(science.get("boundary"), body, "实证边界")
            if "exploratory" in restrictions:
                _require(re.search(r"exploratory|post[ -]hoc|探索性|事后", body, re.I), "事后分析须标为探索性")
            out.update(decision=decision, boundary=boundary)
    return out


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    cmds = parser.add_subparsers(dest="cmd", required=True)
    cmds.add_parser("example")
    cmds.add_parser("bundle").add_argument("path")
    cmds.add_parser("evaluate").add_argument("path")
    options = parser.parse_args()
    data = (example() if options.cmd == "example" else bundle_receipt(options.path)
            if options.cmd == "bundle" else evaluate(_load(options.path)))
    print(json.dumps(data, indent=2, ensure_ascii=False))
