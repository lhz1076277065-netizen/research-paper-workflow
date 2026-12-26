"""Ground narrative review in manuscript text. These checks cannot determine scientific merit."""
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import capabilities as C
import professional_flow as F
import result_links

WRITING = "manuscript-writing"
REVIEW = "manuscript-review"
POLISH = "final-expression"
ROLES = {WRITING, REVIEW, POLISH}
GUIDE = Path(__file__).resolve().parents[1] / "references/scientific-story.md"
PARTS = ("problem", "gap", "finding", "interpretation", "consequence", "boundary")
EMPTY = re.compile(
    r"^(?:本研究|研究结果|本文|此研究|这项研究)?(?:具有重要(?:的)?(?:现实|理论|实践|应用)?意义|"
    r"(?:可|能够|有助于)?为.{0,16}提供(?:了)?(?:一定的|重要的|科学的)?(?:依据|参考|支持)|"
    r"(?:these |our )?(?:findings |results )?(?:have important implications|provide a reference)(?: for practice)?)"
    r"[。.!！]*$", re.I)


def require(condition, message):
    if not condition:
        raise ValueError("科学故事未通过 · " + message)


def normalized(text):
    require(isinstance(text, str), "必须提供文字")
    return " ".join(text.split())


def read(path):
    p = Path(path)
    ext = p.suffix.lower()
    try:
        if ext == ".docx":
            with zipfile.ZipFile(p) as doc:
                member = doc.getinfo("word/document.xml")
                require(member.file_size <= 64 * 1024 * 1024, "Word 正文过大，请附可核对的文本")
                root = ElementTree.fromstring(doc.read(member))
            ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            return normalized(" ".join("".join(x.text or "" for x in para.iter(ns+"t"))
                                       for para in root.iter(ns+"p")))
        if ext == ".pdf":
            return normalized(" ".join(result_links._pdf_pages(p)))
        require(ext in {".md", ".markdown", ".txt", ".tex", ".csv", ".tsv", ".json", ".jsonl", ".rst", ".html"},
                "请提供可核对的稿件或证据文本")
        require(p.stat().st_size <= 32 * 1024 * 1024, "请提供可定位的证据节选")
        return normalized(p.read_text(encoding="utf-8-sig"))
    except (zipfile.BadZipFile, ElementTree.ParseError, UnicodeError) as exc:
        raise ValueError("无法提取原文，请提供可读稿件") from exc


def template(role, excerpt):
    story = dict(manuscript="", retell="", challenge="", response="")
    if excerpt:
        story.update(passage="", function="")
        return story
    story.update(level="", anchors=dict.fromkeys(PARTS, ""), evidence={"path": "", "quote": ""})
    if role == REVIEW:
        story.update(verdict="", critique="")
    if role == POLISH:
        story.update(original="", original_limit="")
    return story


def bind(start, excerpt):
    if start["capability"] not in ROLES:
        require(not excerpt, "局部模式只适用于写作、审稿和润色")
        return None
    if excerpt:
        phase = C.load(start["phase"]["path"])
        require(phase["scope"] == "focused" and len(phase["v4"]["tasks"]) == 1,
                "局部模式仅限用户单独要求的片段")
        require(len(excerpt.strip()) >= 4 and excerpt in read(start["task"]["path"]),
                "请原样引用用户限定范围的请求")
    return dict(guide=F.ref(GUIDE), excerpt=excerpt or "")


def quote(value, body, key):
    text = normalized(value)
    require(len(text) >= 8 and text in body, key + " 需能定位到原文的连续引文")
    return text


def bound(value, paths, label):
    require(isinstance(value, str) and value.strip(), "缺少" + label)
    path = str(Path(value).resolve())
    require(path in paths, label + "必须绑定本步的真实文件")
    return path


def inspect(start, outputs, report):
    role = start["capability"]
    if role not in ROLES:
        return None
    binding = start["v4"].get("story")
    require(binding, "旧稿须按新版重审，保留原稿并 reset 当前步骤")
    F.verify(binding["guide"])
    story = report.get("story")
    require(isinstance(story, dict), "缺少 story，请按起草和审稿指引填写")
    inputs = {r["path"] for r in start["inputs"]}
    products = {str(Path(p).resolve()) for p in outputs}
    paper = bound(story.get("manuscript"), inputs if role == REVIEW else products, "稿件")
    body = read(paper)
    answers = [normalized(story.get(k)) for k in ("retell", "challenge", "response")]
    require(len(set(answers)) == 3 and all(len(v) >= 8 and not EMPTY.fullmatch(v) for v in answers),
            "用自己的话复述贡献，提出最强质疑并作有边界的回答")
    result = dict(manuscript=paper, semantic_verification=False, scope="manuscript")
    if binding["excerpt"]:
        quote(story.get("passage"), body, "局部段落")
        require(len(normalized(story.get("function"))) >= 8, "说明该段在论证中的功能")
        return dict(result, scope="excerpt", verdict="excerpt_only")
    if role == REVIEW:
        verdict = story.get("verdict")
        require(verdict in ("revise", "pass"), "审稿须给出 revise 或 pass")
        critique = normalized(story.get("critique"))
        require(len(critique) >= 8 and any(critique in read(p) for p in products
                if Path(p).suffix.lower() in {".docx", ".md", ".txt", ".pdf", ".tex", ".markdown"}),
                "把具体审稿意见写入审查报告，并引用原句")
        if verdict == "revise":
            return dict(result, verdict="revise", critique=critique)
    anchors = story.get("anchors")
    require(isinstance(anchors, dict), "缺稿件原文")
    texts = {key: quote(anchors.get(key), body, key) for key in PARTS}
    require(len(set(texts.values())) == len(PARTS), "不能重复使用同一句充当全部论证")
    require(not EMPTY.fullmatch(texts["consequence"]), "写清哪项判断、行动或解释如何改变")
    level = story.get("level")
    require(level in ("observed", "conditional", "knowledge"), "区分实测影响、条件性应用和科学认识")
    evidence = story.get("evidence")
    require(isinstance(evidence, dict), "需要结果依据")
    source = bound(evidence.get("path"), inputs, "证据")
    require(source != paper, "不能用受审稿件自证，附原始证据或已核实的结果索引")
    quote(evidence.get("quote"), read(source), "结果证据")
    if role == POLISH:
        original = bound(story.get("original"), inputs, "润色前稿件")
        require(original != source, "请单独绑定原始证据")
        quote(story.get("original_limit"), read(original), "原稿的适用边界")
    for ref in start["v4"]["parents"]:
        parent = C.load(ref["path"])
        prior = parent.get("story")
        if not prior:
            continue
        require(prior["verdict"] == "pass" and prior["scope"] == "manuscript", "须先处理上游退修")
        if role in (POLISH, REVIEW):
            require(prior["manuscript"] == (paper if role == REVIEW else original), "所审或润色版本和上游稿件不一致")
            require(prior["level"] == level, "证据等级改变，须回到写作与审查环节")
    return dict(result, verdict="pass", level=level, evidence=source)
