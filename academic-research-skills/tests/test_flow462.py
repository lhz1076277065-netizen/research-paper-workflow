"""Local, synthetic review chains only. Never start the model or use personal material."""
import json, tempfile, sys, unittest, uuid, zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/common/scripts'))
import panel, review46 as R, phase_control as P, independent as I, workflow, autonomy
import discovery as D, result_discovery as RD

class GeneralWorkflow(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name).resolve()
        self.src=self.base/'source'
        self.src.mkdir()
        self.paper=self.src/'paper.docx'
        self.text='A fictional source with explicit alternative interpretations for analysis.'
        self.guide=self.base/'SKILL.md'
        self.guide.write_text('Independent review guidance for evaluating the submitted evidence and boundaries.')
        P.save(self.src/'venue.json',dict(journal='Example',type='Article',date='2026-01-01',url='https://example.org',
                                        rules='fictional',peers=['first','second']))
        self.make_paper(self.src,self.text)

    def make_paper(self,folder,text):
        (folder/'paper.txt').write_text(text)
        with zipfile.ZipFile(folder/'paper.docx','w') as z:
            z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:r><w:t>'+text+'</w:t></w:r></w:p></w:document>')

    def fake(self,folder,prompt,*args,**kw):
        rec=folder.parent/('.receipts-'+folder.name)
        rec.mkdir()
        task=folder/'followup.json'
        promptfile=rec/'request.txt'
        promptfile.write_text(prompt)
        body='PASS\n'+'Independent local verification of evidence. '*4
        if folder.name=='methods' and not task.exists():
            body=body.replace('PASS','REVISE')+'\n[重大] 补算分母错误'
        if folder.name=='replication':
            body+='\nnegative control 107 213'
        if task.exists():
            for row in P.load(task):
                if 'id' in row:body+='\n核销 '+row['id']+' | fixed | 核实新版本中的分母计算与主张一致'
                elif not self.missing:body+='\n全稿复核 | '+I.sha(folder/'input/paper.docx')
        output=rec/'answer.md'
        output.write_text(body)
        tid=uuid.uuid4().hex
        log=rec/'events.jsonl'
        events=[dict(type='thread.started',thread_id=tid)]
        for cmd,content in [('cat SKILL.md', self.guide.read_text()),('cat input/paper.txt',(folder/'input/paper.txt').read_text()),
                            ('python verify.py','107 213')]:
            events.append(dict(type='item.completed',item=dict(type='command_execution',command=cmd,exit_code=0,aggregated_output=content)))
        events.extend([dict(type='item.completed',item=dict(type='agent_message',text=body)),dict(type='turn.completed')])
        log.write_text(''.join(json.dumps(x)+'\n' for x in events))
        n=5 if folder.parent.name=='recheck2' else 3 if task.exists() else 1
        result=dict(thread=tid,report=str(output),digest=I.sha(output),log=str(log),log_sha=I.sha(log),
                    prompt=I.sha(promptfile),started=n,ended=n+1)
        P.save(rec/'completed.json',result)
        return result

    def simulate(self,final,missing=False,same=False,upgrade=False,interrupted=False,concurrent=False):
        self.missing=missing
        job=self.base/'job'
        state=autonomy.init(job,'fixture',src=self.src,final_scope=final)
        def materials(root,role,receipt):
            return [('guide',self.guide),('paper',root/role/'input/paper.txt')]
        with patch.object(I,'child',side_effect=self.fake) as child,patch.object(R,'_materials',materials),\
             patch('native_dispatch.panel_boundary',return_value={'synthetic':True}),\
             patch.object(panel,'sources',side_effect=lambda roles:{x:self.guide for x in roles}),\
             patch('capabilities.prepare',return_value={'entry':self.guide}):
            autonomy.step(job,state)
            self.assertEqual(state['stage'],'revision')
            new=job/'revision1'
            autonomy.ensurecopy(job/'snapshot',new/'snapshot')
            if not same:self.make_paper(new/'snapshot',self.text+' New evidence.')
            item=P.load(job/'round1/issues.json')[0]
            P.save(new/'changes.json',[dict(id=item['id'],status='fixed',reason='Recalculated estimate',evidence=['snapshot/paper.docx'])])
            with patch.object(autonomy,'worker',return_value=new):
                autonomy.step(job,state)
            autonomy.step(job,state)
            self.assertEqual(child.call_count,6 if same else 12 if final else 7)
            if same:
                self.assertEqual(state['status'],'no_new_evidence')
                self.assertTrue(state['unresolved'])
                return
            follow=job/'recheck1'
            word=new/'snapshot/paper.docx'
            report=R.summarize([job/'round1',follow],word)
            if upgrade:
                self.assertEqual(state['status'],'targeted_review_complete')
                self.assertFalse(report['review_ready'])
                end=job/'recheck2'
                with self.assertRaises(ValueError):
                    panel.complete_same_version(follow,word.parent,end)
                other=self.base/'separate'
                autonomy.init(other,'second study')
                with self.assertRaises(ValueError):
                    panel.complete_same_version(follow,word.parent,other/'end',authorized=True)
                (job/'PAUSE').touch()
                with self.assertRaises(panel.ReviewHold):
                    panel.complete_same_version(follow,word.parent,end,authorized=True)
                (job/'PAUSE').unlink()
                extra=word.parent/'support'
                extra.mkdir()
                (extra/'changed.txt').write_text('new')
                with self.assertRaises(panel.ReviewHold):
                    panel.complete_same_version(follow,word.parent,end,authorized=True)
                (extra/'changed.txt').unlink()
                self.assertEqual(child.call_count,7)
                options=workflow.parse(['resume','--root',str(job),'--once','--final-scope'])
                state.update(version='4.6.2',final_scope=True)
                state.pop('review_rounds_used',None)
                P.save(job/'autonomy.json',state)
                options=workflow.parse(['resume','--root',str(job),'--once'])
                if interrupted:
                    def fail_one(folder,*args,**kwargs):
                        if folder.name=='field':raise OSError('simulated interruption before launch')
                        return self.fake(folder,*args,**kwargs)
                    child.side_effect=fail_one
                    result=workflow.main(options)
                    self.assertEqual(result['status'],'needs_recovery',result)
                    self.assertEqual(len(P.load(job/'.rpw-review-budget.json')),3)
                    child.side_effect=self.fake
                if concurrent:
                    from concurrent.futures import ThreadPoolExecutor
                    def finish(_):
                        return panel.complete_same_version(follow,word.parent,end,authorized=True)
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        reports=list(pool.map(finish,range(2)))
                    self.assertTrue(all(r['review_status']['review_ready'] for r in reports))
                    self.assertEqual(child.call_count,13)
                    self.assertEqual(len(P.load(job/'.rpw-review-budget.json')),3)
                    return
                response=workflow.main(options)
                self.assertEqual(response['stage'],'final',response)
                self.assertEqual(len(list((job/'.rpw-history').glob('*.json'))),1)
                if interrupted:
                    self.assertEqual(child.call_count,14)
                    self.assertEqual(child.call_args.args[0].name,'field')
                    self.assertTrue(panel.complete_same_version(follow,word.parent,end,authorized=True)['review_status']['review_ready'])
                    self.assertEqual(child.call_count,14)
                    return
                self.assertEqual(child.call_count,13)
                latest=P.load(job/'autonomy.json')
                self.assertEqual(latest['review_rounds_used'],2)
                self.assertFalse(panel.verify_submission(end,word)['publication_authorized'])
                same=panel.complete_same_version(follow,word.parent,end,authorized=True)
                self.assertTrue(same['review_status']['review_ready'])
                with self.assertRaises(panel.ReviewHold):
                    panel.complete_same_version(follow,word.parent,job/'again',authorized=True)
                self.assertEqual(child.call_count,13)
                self.assertEqual(len(P.load(job/'.rpw-review-budget.json')),3)
                return
            if final and not missing:
                self.assertTrue(report['review_ready'],report['problems'])
                self.assertEqual(state['stage'],'final')
                self.assertFalse(panel.verify_submission(follow,word)['publication_authorized'])
                self.assertEqual(len(P.load(job/'.rpw-review-budget.json')),2)
                word.write_bytes(b'changed')
                with self.assertRaises(ValueError):panel.verify_submission(follow,word)
            else:
                self.assertFalse(report['review_ready'])
                with self.assertRaises(ValueError):panel.verify_submission(follow,word)
            P.save(follow/'methods/followup.json',[])
            with self.assertRaises(ValueError):panel.review_chain(follow)

    def test_concurrent_same_version(self):self.simulate(False,upgrade=True,concurrent=True)
    def test_resume_missing_seat(self):self.simulate(False,upgrade=True,interrupted=True)
    def test_escalate_signed_targeted_once(self):self.simulate(False,upgrade=True)
    def test_same_version_full_scope_can_finish(self):self.simulate(True)
    def test_missing_final_attestation(self):self.simulate(True,True)
    def test_identical_evidence_stops_before_spending(self):self.simulate(False,same=True)
    def test_targeted_does_not_certify(self):self.simulate(False)

    def test_non_numeric_requires_independent_trace(self):
        source=self.src/'sources'
        source.mkdir()
        text=['The selected material supports this interpretation.','Other material contradicts the proposed mechanism.']
        (source/'doc.txt').write_text('\n'.join(text))
        venue=self.src/'venue.json'
        P.save(venue,dict(study_kind='qualitative'))
        report=self.base/'report.md'
        report.write_text('\n'.join(name+' | sources/doc.txt | '+v+' | Checked evidence and alternatives' for name,v in zip(['依据','反例'],text)))
        log=self.base/'events.jsonl'
        log.write_text(json.dumps(dict(type='item.completed',item=dict(type='command_execution',command='cat input/sources/doc.txt',
                                                                   exit_code=0,aggregated_output='\n'.join(text)))))
        seat=dict(report=str(report),log=str(log))
        self.assertTrue(R.replication_supported({},self.src,seat))
        P.save(venue,dict(study_kind='mixed'))
        self.assertFalse(R.replication_supported({},self.src,seat))
        P.save(venue,dict(study_kind='qualitative'))
        log.write_text('')
        self.assertFalse(R.replication_supported({},self.src,seat))

    def test_project_mapping_and_research_type(self):
        repo=self.base/'src'
        repo.mkdir()
        (self.base/'tests').mkdir()
        task=self.base/'question.md'
        task.write_text('Interaction between fictional groups.\nSoftware availability\nReferences\nA software paper')
        args=SimpleNamespace(excerpt=None,repository=str(self.base),profile=None,software=False,cutoff=None,columns=None)
        start=dict(capability='analysis-execution',task=dict(path=str(task)),inputs=[])
        self.assertFalse(D.setup(self.base,start,args)['software'])
        args.software=True
        self.assertTrue(D.setup(self.base,start,args)['software'])
        result=RD.screen([dict(labelA=1,labelB=2,score=3)],[2],dict(reference='labelA',alternative_reference='labelB',prediction='score'))
        self.assertIn('reference_sensitive',[x['kind'] for x in result])

    def test_project_cannot_resume_with_another_paper(self):
        job=self.base/'job'
        autonomy.init(job,'fixture',src=self.src)
        self.make_paper(self.src,'An unrelated paper')
        with self.assertRaises(ValueError):autonomy.init(job,'fixture',src=self.src)
        self.assertEqual((job/'snapshot/paper.txt').read_text(),self.text)

    def test_unsuitable_snapshot_never_consumes_a_slot(self):
        bad=self.base/'empty'
        bad.mkdir()
        job=self.base/'paper'
        job.mkdir()
        with patch.object(I,'child') as worker:
            with self.assertRaises(ValueError):panel.review(bad,job/'panel')
            worker.assert_not_called()
        self.assertFalse((job/'.rpw-review-budget.json').exists())
