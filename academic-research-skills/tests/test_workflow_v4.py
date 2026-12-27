"""Offline integration tests. Pinned upstream sources must be provisioned first."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'skills/research-paper-workflow/scripts'))
import workflow as W

STORY = {
    'problem':'巡检队每周只能复查十处站点。',
    'gap':'按年均值排序可能遗漏短时异常。',
    'finding':'历史回放中二十次异常的覆盖从八次增至十二次。',
    'interpretation':'固定名额下，排序依据会影响哪些异常被纳入名单。',
    'consequence':'巡检队可先并行试排，记录新增命中及对应路程。',
    'boundary':'回放无法说明现场事故是否减少。'
}
PAPER='\n'.join(STORY.values())
CRITIQUE='回放限定了应用范围，试排建议没有预设现场收益。'

class Project(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.task=self.root/'request.txt'
        self.task.write_text('Evaluate the observed mean, with sample size and uncertainty.')
        self.data=self.root/'sample.csv'
        self.data.write_text('1\n2\n3\n')
        self.evidence=self.root/'evidence.txt'
        self.evidence.write_text('合成场景，二十次异常的覆盖从八次增至十二次。未测试现场效果。')
        self.draft=self.root/'draft.md'
        self.draft.write_text(PAPER)
        self.steps='data-preparation analysis-execution robustness-reproducibility paper-deep-reading manuscript-writing'.split()
    def call(self,*args):
        return W.main(W.parse(['--root',str(self.root),*map(str,args)]))
    def init(self,*steps):
        return self.call('init','--goal','sample mean','--steps',*(steps or self.steps))
    def begin(self,k,*extra):
        if k in W.Story.ROLES:
            extra=('--input',self.evidence,*extra)
            if k in (W.Story.REVIEW,W.Story.POLISH):
                extra=('--input',self.draft,*extra)
        if k in ('analysis-execution','robustness-reproducibility'):
            extra=('--input',self.evidence,*extra)
        return self.call('begin',k,'--task',self.task,'--input',self.data,*extra)
    def run_job(self,k,output,wrong=False,deterministic=False):
        main=self.root/(k+'.py')
        verify=self.root/(k+'-verify.py')
        main.write_text("""import statistics,sys,pathlib,json
p=pathlib.Path
values=list(map(float,p(sys.argv[1]).read_text().split()))
result=dict(stage=__file__,n=len(values),mean=statistics.mean(values),sd=statistics.stdev(values))
p(sys.argv[-1]).write_text(json.dumps(result))
""")
        verify.write_text("""import sys,pathlib,json,hashlib
data=pathlib.Path(sys.argv[-1]).read_bytes()
r=json.loads(data)
x=list(map(float,pathlib.Path(sys.argv[1]).read_text().split()))
assert r['mean']==sum(x)/len(x) and r['n']==len(x) and r['sd']==1
print(json.dumps({'passed':True,'outputs':[hashlib.sha256(data).hexdigest()]}))
""")
        if wrong:
            verify.write_text('print("{}")')
        return self.call('run',k,'--script',main,'--verify',verify,'--output',output,*(['--deterministic'] if deterministic else []))

    def test_reuse_verified_execution(self):
        k='data-preparation'
        self.init(k)
        self.begin(k)
        out=self.root/'result.txt'
        original=self.run_job(k,out,deterministic=True)
        with patch.object(W.P,'run',side_effect=AssertionError('duplicate execution')):
            reused=self.run_job(k,out,deterministic=True)
            self.assertTrue(reused['reused'])
            self.assertEqual(reused['new_processes'],0)
            self.assertEqual(original['attempt'],reused['attempt'])
            with self.assertRaises(ValueError):self.run_job(k,out,wrong=True,deterministic=True)
            out.write_text('changed')
            with self.assertRaises(ValueError):self.run_job(k,out,deterministic=True)

    def report(self,info,out):
        p=Path(info['report'])
        w=W.C.load(p)
        w['review']='Synthetic fixture for structural validation only'
        lines=[l for l in Path(info['source']).read_text().splitlines() if len(l.strip())>20]
        for i,action in enumerate(w['actions']):
            action.update(source_excerpt=lines[i],output=str(out),output_excerpt=out.read_text()[:80],applied='fixture '+action['item'])
        if 'discovery' in w:
            d=w['discovery']
            data=Path(info['discovery'])
            if (p.parent/'run.json').exists():
                data=Path(W.C.load(p.parent/'run.json')['discovery']['path'])
            report=W.C.load(data)
            d.update(decision='narrow',primary='固定名额下比较同一批次的观测。',alternative='样本构成差异可以导致表面变化。',
                     test='复核全部可用观测和计数。',outcome='样本的描述不足以支持外部推断。',limit='这是离线验收示例，不能代替科学判断。',
                     evidence=dict(path=str(self.evidence),quote=self.evidence.read_text()[:14]),
                     specialist={x:'核查材料边界与样本单位，未能检验外推。' for x in d['specialist']},
                     addressed={x['id']:'核对该条观测，仅作结构测试。' for t in report['tables'] for x in t.get('findings',[])})
        if 'story' in w:
            role=info['step']
            story=w['story']
            story.update(manuscript=str(self.draft if role==W.Story.REVIEW else out),
                         retell='同等名额下短时峰值能改变优先核查顺序。',
                         challenge='更多命中是否必然意味着现场事故更少？',
                         response='历史回放没有干预对照，建议只作并行试排。')
            if 'passage' in story:
                story.update(passage=STORY['boundary'],function='避免将回放结果解释成现场因果效益。')
            else:
                story.update(anchors=STORY.copy(),level='conditional',
                             evidence=dict(path=str(self.evidence),quote='二十次异常的覆盖从八次增至十二次'))
                if role==W.Story.REVIEW:
                    story.update(verdict='pass',critique=CRITIQUE)
                if role==W.Story.POLISH:
                    story.update(original=str(self.draft),original_limit=STORY['boundary'])
        W.P.save(p,w)
    def test_end_to_end(self):
        self.init()
        for k in self.steps:
            info=self.begin(k)
            out=self.root/(k+'.txt')
            if k in W.EXEC:
                self.run_job(k,out)
            else:
                out.write_text('Synthetic sample size 3, observed mean 2, sd 1. No population inference.')
            if k==W.Story.WRITING:
                out.write_text(PAPER)
            self.report(info,out)
            self.call('finish',k,'--output',out)
            self.call('check',k)
        self.call('check')
        (self.root/'analysis-execution.txt').write_text('tampered')
        rows=self.call('status')['steps']
        self.assertEqual(rows['manuscript-writing'],'blocked')
        self.assertEqual(rows['paper-deep-reading'],'verified')
        self.assertEqual(rows['data-preparation'],'verified')
        with self.assertRaises(ValueError):self.call('check')
    def test_no_claim_without_run(self):
        k='analysis-execution'
        self.init(k)
        info=self.begin(k)
        o=self.root/'fake'
        o.write_text('Fake calculation already completed.')
        self.report(info,o)
        with self.assertRaises((ValueError,OSError)):self.call('finish',k,'--output',o)
        with self.assertRaises(ValueError):self.run_job(k,self.root/'bad',True)
        with self.assertRaises(ValueError):self.call('check')
    def test_every_route(self):
        self.init(*W.RULES)
        self.assertEqual(set(W.RULES),set(W.INDEX['professional_routes']))
        entries=W.INDEX['capabilities']+W.INDEX['additional_entries']
        self.assertEqual(len(set(c['repository'] for c in entries)),14)
        for c in entries:W.C.prepare(c,W.CACHE)
        for k in W.RULES:
            with self.subTest(k=k),tempfile.TemporaryDirectory() as folder:
                old=self.root
                try:
                    self.root=Path(folder)
                    self.init(k)
                    if k in ('citation-audit','submission-packaging'):
                        info=self.begin(k,'--input',self.draft,'--offline')
                    else:
                        info=self.begin(k)
                    out=self.root/'result.md'
                    out.write_text((CRITIQUE if k==W.Story.REVIEW else PAPER) if k in W.Story.ROLES
                                   else 'Fixture only. No substantive judgment is claimed.')
                    self.report(info,out)
                    p=Path(info['report'])
                    work=W.C.load(p)
                    W.P.save(p,dict(work,actions=work['actions'][:1]))
                    with self.assertRaises(ValueError):self.call('finish',k,'--output',out)
                    W.P.save(p,work)
                    if k in W.EXEC:
                        out=self.root/'calculation'
                        self.run_job(k,out)
                        self.report(info,out)
                    if k=='submission-packaging':
                        with self.assertRaises(ValueError):self.call('finish',k,'--output',out)
                    else:
                        self.call('finish',k,'--output',out)
                        if k in ('journal-intelligence','citation-audit'):
                            with self.assertRaises(ValueError):self.call('check')
                        else:self.call('check')
                finally:self.root=old
    def test_resume_and_guard(self):
        p=self.root/'AGENTS.override.md'
        p.write_text('Keep this\n')
        state=self.init()
        self.assertTrue(p.read_text().startswith('Keep this\n'))
        self.assertEqual(W.locate(self.root/'chapter'),self.root)
        self.assertIsNone(W.locate(self.root.parent))
        with self.assertRaises(ValueError):self.init()
        with self.assertRaises(ValueError):self.begin('analysis-execution')
        s=W.P.load(state['phase'])
        s['status']='paused'
        W.P.save(state['phase'],s)
        with self.assertRaises(ValueError):self.begin('data-preparation')
    def test_fallback(self):
        self.init('research-design')
        original=W.C.prepare
        def offline(c,*args,**kwargs):
            if c['id']=='sleep-experiment-plan':raise W.C.CapabilityError('fixture unavailable')
            return original(c,*args,**kwargs)
        with patch.object(W.C,'prepare',offline):
            info=self.begin('research-design')
            self.assertTrue(info['fallback'])
            self.assertIn('kdense-design',info['source'])
    def test_diagnostic_and_retry(self):
        k='paper-deep-reading'
        self.init(k)
        info=self.begin(k,'--diagnostic')
        out=self.root/'excerpt'
        out.write_text('Exploratory reading cannot establish final evidence.')
        self.report(info,out)
        self.call('finish',k,'--output',out)
        with self.assertRaises(ValueError):self.call('check')
        self.call('reset',k,'--reason','formal review')
        self.begin(k)
        self.assertEqual(self.call('status')['steps'][k],'running')
    def test_adopt_preserves_budget(self):
        state=W.P.init('focused','historic',minutes=57,authority='fixture')
        W.P.save(self.root/'phase.json',state)
        with self.assertRaises(ValueError):self.init()
        self.call('init','--adopt','phase.json','--steps','paper-deep-reading')
        self.assertEqual(W.P.load(self.root/'phase.json')['deadline'],state['deadline'])
    def test_parallel_init(self):
        import subprocess
        command=[sys.executable,W.__file__,'init','--root',str(self.root),'--goal','fixture','--steps','citation-audit']
        procs=[subprocess.Popen(command,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) for _ in range(2)]
        self.assertEqual(sorted(x.wait() for x in procs),[0,2])
        self.assertEqual((self.root/'AGENTS.md').read_text().count(W.MARK),1)
    def test_non_numeric(self):
        k='analysis-execution'
        self.init(k)
        profile=self.root/'profile.json'
        W.P.save(profile,dict(service='interpret',facts={'has_primary_sources':True}))
        info=self.begin(k,'--profile',profile,'--source','scholar-analysis')
        self.assertEqual(info['next'],'finish')
    def test_extension_binding(self):
        k='paper-deep-reading'
        self.init(k)
        ext=self.root/'ext.json'
        impl=self.root/(k+'.py')
        impl.write_text('print(1)')
        entry=W.C.prepare(W.C.entry(W.INDEX,'nature-reader'),W.CACHE)
        W.P.save(ext,dict(examined={'nature-reader':Path(entry['entry']).read_text()[:80]},gap='fixture gap',source='fixture code',equivalence='fixture comparison',implementation=W.F.ref(impl)))
        info=self.begin(k,'--extension',ext)
        out=self.root/'extension-result'
        with self.assertRaises(ValueError):self.run_job(k,out)
        self.call('reset',k,'--reason','correct extension')
        W.P.save(ext,dict(W.P.load(ext),implementation=W.F.ref(impl)))
        info=self.begin(k,'--extension',ext)
        self.run_job(k,out)
        self.report(info,out)
        self.call('finish',k,'--output',out)
        self.call('check')
        impl.write_text('different implementation')
        with self.assertRaises(ValueError):self.call('check')
    def test_full_stage(self):
        state=self.call('init','--goal','test study','--full','--local-data')
        self.assertEqual(set(state['next']),{'research-intake','literature-discovery'})
        with self.assertRaises(ValueError):self.begin('data-discovery')
        with self.assertRaises(ValueError):self.call('check')
    def test_status_does_not_write(self):
        self.init('paper-deep-reading')
        method=Path.open
        def readonly(p,mode='r',*args,**kwargs):
            if any(flag in mode for flag in 'wa+x'):
                raise PermissionError(str(p))
            return method(p,mode,*args,**kwargs)
        with patch.object(Path,'open',readonly):
            self.assertEqual(self.call('status')['next'],['paper-deep-reading'])
            with self.assertRaises(ValueError):self.call('check')
    def test_native_required_and_bound(self):
        k='data-preparation'
        self.init(k)
        info=self.begin(k)
        self.assertTrue(info['native'])
        out=self.root/'profile.txt'
        job=self.run_job(k,out)
        self.report(info,out)
        self.call('finish',k,'--output',out)
        self.call('check')
        log=Path(job['native'][0]['result']['path'])
        self.assertEqual(W.C.load(log)['analysis']['column_count'],1)
        log.write_text('{}')
        with self.assertRaises(ValueError):self.call('check')
    def test_technical_report_and_recycled_or_empty_anchors_rejected(self):
        k=W.Story.WRITING
        self.init(k)
        info=self.begin(k)
        out=self.root/'draft-result.md'
        out.write_text('完成建模、比较和实验，准确率更高。本研究具有重要实践意义。')
        self.report(info,out)
        with self.assertRaisesRegex(ValueError,'科学故事'):self.call('finish',k,'--output',out)
        out.write_text(PAPER+'本研究具有重要实践意义。')
        self.report(info,out)
        p=Path(info['report'])
        for key,value in [('consequence','本研究具有重要实践意义。'),('finding',STORY['gap']),('gap','虚构一段文献中没有的主张。')]:
            w=W.P.load(p)
            w['story']['anchors']=dict(STORY,**{key:value})
            W.P.save(p,w)
            with self.assertRaisesRegex(ValueError,'科学故事'):self.call('finish',k,'--output',out)
        self.report(info,out)
        w=W.P.load(p)
        w['story']['evidence']['quote']='不存在的对照和应用成效。'
        W.P.save(p,w)
        with self.assertRaisesRegex(ValueError,'结果证据'):self.call('finish',k,'--output',out)
    def test_reviewer_can_reject_a_report_without_faking_anchors(self):
        k=W.Story.REVIEW
        self.init(k,W.Story.POLISH)
        self.draft.write_text('只报告算法性能，没有任何应用信息。')
        info=self.begin(k)
        out=self.root/'review.md'
        out.write_text('正文只有准确率，补充实际巡检条件及可用性限制后再审。')
        self.report(info,out)
        p=Path(info['report'])
        w=W.P.load(p)
        w['story'].update(verdict='revise',critique=out.read_text(),anchors={},evidence={})
        W.P.save(p,w)
        done=self.call('finish',k,'--output',out)
        self.assertEqual(done['story']['verdict'],'revise')
        self.assertEqual(self.call('status')['steps'][k],'needs_revision')
        with self.assertRaises(ValueError):self.begin(W.Story.POLISH)
        with self.assertRaises(ValueError):self.call('check')
    def test_fragment_is_not_full_paper(self):
        k=W.Story.WRITING
        self.init(k)
        with self.assertRaises(ValueError):self.begin(k,'--excerpt','只润色一句')
        self.task.write_text('请只改讨论最后一句')
        info=self.begin(k,'--excerpt','只改讨论最后一句')
        out=self.root/'excerpt.md'
        out.write_text(STORY['boundary'])
        self.report(info,out)
        self.call('finish',k,'--output',out)
        self.assertEqual(self.call('check')['story'][k]['verdict'],'excerpt_only')
        with self.assertRaises(ValueError):self.call('add','--steps','submission-packaging')
    def test_story_revision_chain(self):
        self.init(W.Story.WRITING,W.Story.REVIEW,W.Story.POLISH)
        for k in (W.Story.WRITING,W.Story.REVIEW,W.Story.POLISH):
            info=self.begin(k)
            out=self.root/(k+'.md')
            out.write_text(CRITIQUE if k==W.Story.REVIEW else PAPER)
            self.report(info,out)
            p=Path(info['report'])
            w=W.P.load(p)
            if k==W.Story.POLISH:
                w['story']['level']='observed'
                W.P.save(p,w)
                with self.assertRaisesRegex(ValueError,'证据等级'):self.call('finish',k,'--output',out)
                w['story']['level']='conditional'
                W.P.save(p,w)
            self.call('finish',k,'--output',out)
            if k==W.Story.WRITING:self.draft=out
        self.assertEqual(len(self.call('check')['story']),3)
        self.evidence.write_text('替换为另一份资料')
        with self.assertRaises(ValueError):self.call('check')
    def test_docx_anchors_split_across_runs(self):
        import zipfile
        k=W.Story.WRITING
        self.init(k)
        info=self.begin(k)
        out=self.root/'paper.docx'
        paragraphs=''.join('<w:p><w:r><w:t>'+s[:3]+'</w:t></w:r><w:r><w:t>'+s[3:]+'</w:t></w:r></w:p>'
                           for s in STORY.values())
        with zipfile.ZipFile(out,'w') as z:
            z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+paragraphs+'</w:body></w:document>')
        p=Path(info['report'])
        draft=self.root/'raw.txt'
        draft.write_text(PAPER)
        self.report(info,draft)
        w=W.P.load(p)
        w['story']['manuscript']=str(out)
        for a in w['actions']:
            a.update(output=str(out),output_sha256=W.F.ref(out)['sha256'],observation='回读 Word 段落和风险边界')
        W.P.save(p,w)
        self.call('finish',k,'--output',out)
        self.assertEqual(self.call('check')['story'][k]['level'],'conditional')
    def test_knowledge_only_is_permitted(self):
        k=W.Story.WRITING
        self.init(k)
        self.evidence.write_text('有限样本下两种测量无法区分这两个解释。')
        info=self.begin(k)
        out=self.root/'theory.md'
        content=dict(problem='同一观测能否对应两种生成过程？',gap='单一均值可能隐藏截然不同的分布。',finding='有限样本下两种测量无法区分这两个解释。',
                     interpretation='仅凭总体均值不能唯一识别生成过程。',consequence='后续检验应保留分布尾部的信息。',boundary='本结论只适用于所比较的两种解释。')
        out.write_text('\n'.join(content.values()))
        self.report(info,out)
        p=Path(info['report'])
        w=W.P.load(p)
        w['story'].update(level='knowledge',anchors=content,retell='均值相同不足以识别生成过程。',
                          challenge='能否由均值相同断言模型等效？',response='只能说当前测量无法区分这两种解释。')
        w['story']['evidence']['quote']=self.evidence.read_text()
        W.P.save(p,w)
        self.call('finish',k,'--output',out)
        self.assertEqual(self.call('check')['story'][k]['level'],'knowledge')
    def test_story_requires_discovery_and_explains_each_candidate(self):
        self.data.write_text('id,group,before,after\na,west,2,6\nb,east,4,3\n')
        k=W.Story.WRITING
        self.init(k)
        info=self.begin(k)
        self.assertIn('discovery',info)
        out=self.root/'findings.md'
        out.write_text(PAPER)
        self.report(info,out)
        p=Path(info['report'])
        good=W.C.load(p)
        self.assertTrue(good['discovery']['addressed'])
        for key in ('alternative','outcome','specialist','addressed','evidence'):
            w=json.loads(json.dumps(good))
            del w['discovery'][key]
            W.P.save(p,w)
            with self.assertRaises(ValueError):self.call('finish',k,'--output',out)
        W.P.save(p,good)
        self.call('finish',k,'--output',out)
        self.assertGreater(self.call('check')['discovery'][k]['reviewed'],0)
        Path(info['discovery']).write_text('{}')
        with self.assertRaises(ValueError):self.call('check')
    def test_analysis_scans_new_output_without_prompt(self):
        k='analysis-execution'
        self.init(k)
        info=self.begin(k)
        out=self.root/'results.csv'
        impl=self.root/'estimate.py'
        impl.write_text('import pathlib,sys; pathlib.Path(sys.argv[-1]).write_text("id,actual,prediction\\na,1,2\\nb,7,3\\n")')
        verify=self.root/'verify.py'
        verify.write_text("""import pathlib,sys,hashlib,json
b=pathlib.Path(sys.argv[-1]).read_bytes()
assert b.splitlines()[1:]==[b'a,1,2',b'b,7,3']
print(json.dumps(dict(passed=True,outputs=[hashlib.sha256(b).hexdigest()])))""")
        receipt=self.call('run',k,'--script',impl,'--verify',verify,'--output',out)
        latest=W.C.load(receipt['discovery']['path'])
        self.assertEqual(latest['tables'][-1]['findings'][0]['case'],'b')
        self.report(info,out)
        self.call('finish',k,'--output',out)
        self.assertEqual(self.call('check')['discovery'][k]['report'],receipt['discovery'])
