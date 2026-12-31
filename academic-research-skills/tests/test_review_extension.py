"""Synthetic, offline project history. No model calls or real author material."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/common/scripts'))
import test_flow462
import autonomy, continuity47 as C, independent as I, panel, phase_control as P, review46 as R, workflow


class ReviewExtension(unittest.TestCase):
    def setUp(self):
        example=test_flow462.GeneralWorkflow()
        example.setUp()
        self.addCleanup(example.doCleanups)
        example.missing=False
        self.root=example.base/'case'
        self.src=example.src
        self.initial=self.root/'round1'
        self.follow=self.root/'recheck1'
        self.last=self.root/'recheck2'
        self.end=self.root/'recheck3'
        self.record=self.root/'.rpw-review-budget.json'
        self.answer=self.root/'authorization.txt'
        self.author=False
        self.finding='补算独立对照'
        self.verdict='REVISE'
        self.academic_votes={}
        autonomy.init(self.root,'Synthetic paper')
        self.answer.write_text('同意本篇追加一次复审。')

        def synthetic(folder,*args,**kwargs):
            record=example.fake(folder,*args,**kwargs)
            # One seat finds a new issue in the first follow-up. Use a disjoint
            # proof so the next change does not invalidate the preceding fix.
            report=Path(record['report'])
            body=report.read_text()
            if folder.parent==self.follow and folder.name=='methods':
                body=body.replace('PASS',self.verdict)+'\n[一般] '+self.finding
            if self.author and folder.parent==self.initial and folder.name=='editor':
                body=body.replace('PASS','REVISE')+'\n[一般] 署名和真实贡献待作者本人确认'
            if folder.parent in self.academic_votes:
                # Isolate a contradictory vote from any open finding or missing signature.
                if folder.parent==self.initial:
                    body='PASS\n'+body.split('\n',1)[1].split('\n[重大]',1)[0]
                    body+='\n全稿复核 | '+I.sha(folder/'input/paper.docx')
                vote=self.academic_votes[folder.parent].get(folder.name,'PASS')
                reason='关键科学结论不可复现' if vote!='PASS' else '核实了本席全部实证'
                body+=f'\n学术整稿判定 | {vote} | {reason}'
            report.write_text(body)
            log=Path(record['log'])
            events=[json.loads(line) for line in log.read_text().splitlines()]
            events[-2]['item']['text']=body
            log.write_text(''.join(json.dumps(event)+'\n' for event in events))
            n=[self.initial,self.follow,self.last,self.end].index(folder.parent)*2
            record.update(digest=I.sha(report),log_sha=I.sha(log),started=n,ended=n+1)
            P.save(report.parent/'completed.json',record)
            return record

        self.worker=self.enterContext(patch.object(I,'child',side_effect=synthetic))
        self.enterContext(patch.object(R,'_materials',lambda root,role,receipt:[
            ('guide',example.guide),('paper',root/role/'input/paper.txt')]))
        self.enterContext(patch('native_dispatch.panel_boundary',return_value={'synthetic':True}))
        self.enterContext(patch.object(panel,'sources',side_effect=lambda roles:{x:example.guide for x in roles}))
        self.enterContext(patch('capabilities.prepare',return_value={'entry':example.guide}))

    def revise(self,parent,root,*,final=False,academic=False):
        issue=next(x for x in R.tasks(P.load(parent/'frozen.json')['seats']) if x['role']=='methods')
        proof=self.src/'support'/(root.name+'.txt')
        proof.parent.mkdir(exist_ok=True)
        proof.write_text('Independent calculation for '+issue['id'])
        assignment=self.root/(root.name+'.json')
        P.save(assignment,dict(methods=[dict(issue,response=dict(status='fixed',reason='Recalculated values',
               proof={str(proof.relative_to(self.src)):I.sha(proof)}))]))
        args=workflow.parse(['recheck','--root',str(root),'--panel-root',str(parent),
                            '--assignments',str(assignment),'--snapshot',str(self.src)]
                            +(['--final-scope'] if final else [])+(['--academic-only'] if academic else []))
        return workflow.main(args)

    def request(self,parent):
        return dict(project=C.identity(self.root),source=self.answer.name,sha256=I.sha(self.answer),
                    quote=self.answer.read_text(),additional=1,parent_sha256=I.sha(parent/'frozen.json'))

    def test_explicit_extension_once_only_at_chain_head(self):
        panel.review(self.src,self.initial)
        self.revise(self.initial,self.follow)
        self.revise(self.follow,self.last)
        self.assertEqual(C.preview(self.root)['followups_left'],0)
        self.assertEqual(self.worker.call_count,8)
        with self.assertRaises(panel.ReviewHold):
            panel.complete_same_version(self.last,self.src,self.end,authorized=True)
        request=self.request(self.last)
        with self.assertRaises(ValueError):panel.extend_review(self.root,self.follow,self.request(self.follow))
        for changes in (dict(project='other'),dict(quote='unrelated'),dict(sha256='0'*64),dict(parent_sha256='0'*64),
                        dict(additional=0),dict(additional=True),dict(additional=1.5)):
            with self.assertRaises(ValueError):panel.extend_review(self.root,self.last,dict(request,**changes))
        prior=I.sha(self.record)
        manifest=self.root/'grant.json'
        P.save(manifest,request)
        result=workflow.main(workflow.parse(['extend-review','--root',str(self.root),
                                           '--panel-root',str(self.last),'--manifest',str(manifest)]))
        self.assertFalse(result['dispatch'] or result['publication_authorized'])
        self.assertEqual(result['followup_limit'],3)
        self.assertTrue(panel.extend_review(self.root,self.last,request)['reused'])
        self.assertEqual(I.sha(self.record),prior)
        self.assertEqual(self.worker.call_count,8)
        with self.assertRaises(ValueError):panel.extend_review(self.root,self.last,dict(request,additional=2))
        self.assertEqual(C.preview(self.root)['followups_left'],1)
        grant=self.root/'.rpw-review-extensions'/(result['receipt']+'.json')
        self.assertNotIn(request['quote'],grant.read_text())
        self.answer.write_text('changed')
        with self.assertRaises(ValueError):panel.complete_same_version(self.last,self.src,self.end,authorized=True)
        self.answer.write_text(request['quote'])
        review=panel.complete_same_version(self.last,self.src,self.end,authorized=True)
        self.assertTrue(review['review_status']['review_ready'])
        self.assertEqual(self.worker.call_count,14)
        self.assertEqual(C.preview(self.root)['followups_left'],0)
        self.assertEqual(len(P.load(self.record)),4)
        with self.assertRaises(ValueError):panel.extend_review(self.root,self.end,self.request(self.end))

    def test_reserved_legacy_round_can_finish_without_another_charge(self):
        panel.review(self.src,self.initial)
        self.revise(self.initial,self.follow)
        self.revise(self.follow,self.last)
        original=self.worker.side_effect
        def omit_one(folder,*args,**kwargs):
            if folder.name=='editor':raise OSError('interrupted')
            return original(folder,*args,**kwargs)
        self.worker.side_effect=omit_one
        with patch.object(panel,'followup_limit',return_value=3),self.assertRaisesRegex(ValueError,'未收齐'):
            panel.complete_same_version(self.last,self.src,self.end,authorized=True)
        before=I.sha(self.record)
        self.worker.side_effect=original
        result=panel.complete_same_version(self.last,self.src,self.end,authorized=True)
        self.assertTrue(result['review_status']['review_ready'])
        self.assertEqual(self.worker.call_count,15)
        self.assertEqual(I.sha(self.record),before)
        self.assertEqual(panel.extend_review(self.root,self.end,self.request(self.end))['followup_limit'],4)

    def test_professional_project_preview_and_stale_branch(self):
        self.root.joinpath('autonomy.json').rename(self.root/'unused.json')
        P.save(self.root/'.research-v4/project.json',dict(id='demo',phase='phase.json'))
        P.save(self.root/'phase.json',dict(id='demo'))
        panel.review(self.src,self.initial)
        self.revise(self.initial,self.follow)
        with patch.object(workflow,'assess',return_value={}):
            self.assertEqual(C.preview(self.root)['followups_left'],1)
        with self.assertRaises(panel.ReviewHold):
            self.revise(self.initial,self.root/'different')
        self.assertEqual(self.worker.call_count,7)
        self.assertEqual(len(P.load(self.record)),2)

    def test_legacy_prompt_compatible_but_wrong_role_is_not(self):
        old=panel.prompt('editor').removesuffix(R.SCIENCE_PROTOCOL)
        digest=I.hashlib.sha256(old.encode()).hexdigest()
        self.assertTrue(panel.prompt_matches(digest,'editor'))
        self.assertFalse(panel.prompt_matches(digest,'field'))

    def assert_project_isolation(self,**options):
        panel.review(self.src,self.initial)
        other=self.root.parent/'second-project'
        autonomy.init(other,'Different paper')
        (other/'PAUSE').touch()
        before=I.sha(self.record)
        self.follow=other/'recheck1'
        with self.assertRaises(ValueError):
            self.revise(self.initial,self.follow,**options)
        self.assertFalse(self.follow.exists())
        self.assertEqual(self.worker.call_count,6)
        self.assertEqual(I.sha(self.record),before)

    def test_assignment_recheck_cannot_write_to_another_project(self):
        self.assert_project_isolation()

    def test_final_recheck_cannot_write_to_another_project(self):
        self.assert_project_isolation(final=True)

    def test_academic_recheck_cannot_write_to_another_project(self):
        self.assert_project_isolation(final=True,academic=True)

    def assert_conflict_blocks_clearance(self,folder,report):
        self.assertEqual(report['latest']['passed'],6)
        self.assertEqual(report['latest']['academic_votes']['citations'],self.academic_votes[folder]['citations'])
        with self.subTest(gate='review_ready'):
            self.assertFalse(report['review_ready'])
        with self.subTest(gate='verify_submission'):
            with self.assertRaises(ValueError):
                panel.verify_submission(folder,self.src/'paper.docx')

    def test_consistent_first_round_pass_still_clears_review(self):
        self.academic_votes[self.initial]={}
        panel.review(self.src,self.initial)
        report=R.summarize([self.initial],self.src/'paper.docx')
        self.assertTrue(report['review_ready'])
        panel.verify_submission(self.initial,self.src/'paper.docx')
        self.assertFalse(report['publication_authorized'])

    def test_first_round_pass_with_academic_revise_is_not_clear(self):
        self.academic_votes[self.initial]={'citations':'REVISE'}
        panel.review(self.src,self.initial)
        report=R.summarize([self.initial],self.src/'paper.docx')
        self.assert_conflict_blocks_clearance(self.initial,report)

    def test_final_recheck_pass_with_academic_blocked_is_not_clear(self):
        self.academic_votes[self.last]={'citations':'BLOCKED'}
        panel.review(self.src,self.initial)
        self.revise(self.initial,self.follow)
        result=self.revise(self.follow,self.last,final=True)
        self.assert_conflict_blocks_clearance(self.last,result['review_status'])

    def test_academic_pass_keeps_author_issue(self):
        self.author=True
        panel.review(self.src,self.initial)
        self.revise(self.initial,self.follow)
        with self.assertRaises(panel.ReviewHold):
            self.revise(self.follow,self.root/'ordinary',final=True)
        result=self.revise(self.follow,self.last,final=True,academic=True)
        assignments=P.load(self.last/'assignments.json')
        self.assertTrue(panel.academic_scope(assignments))
        self.assertEqual(len(result['seats']),6)
        self.assertTrue(result['review_status']['author_items'])
        self.assertFalse(result['review_status']['review_ready'])
        assignments['editor'][-1].pop('academic_only')
        with self.assertRaises(ValueError):panel.academic_scope(assignments)

    def test_same_version_scientific_review_after_author_only_revision(self):
        self.finding='作者本人确认经费声明'
        panel.review(self.src,self.initial)
        self.revise(self.initial,self.follow)
        with self.assertRaises(panel.ReviewHold):
            panel.complete_same_version(self.follow,self.src,self.last,authorized=True)
        result=workflow.main(workflow.parse(['recheck','--root',str(self.last),'--panel-root',str(self.follow),
            '--snapshot',str(self.src),'--final-scope','--academic-only']))
        self.assertTrue(result['review_status']['latest']['academic_only'])
        self.assertTrue(result['review_status']['author_items'])
        self.assertFalse(result['review_status']['review_ready'])
        with self.assertRaises(panel.ReviewHold):
            panel.complete_same_version(self.last,self.src,self.end,authorized=True,academic_only=True)
        self.assertEqual(self.worker.call_count,13)

    def assert_mixed_finding_requires_work(self,finding):
        self.finding=finding
        panel.review(self.src,self.initial)
        result=self.revise(self.initial,self.follow)
        latest=result['review_status']['latest']['current_findings']
        with self.subTest(check='classification'):
            self.assertTrue(latest['actionable'])
            self.assertFalse(latest['author_only'])
        with self.subTest(check='dispatch'):
            with self.assertRaises(panel.ReviewHold):
                panel.complete_same_version(self.follow,self.src,self.last,authorized=True,academic_only=True)
            self.assertEqual(self.worker.call_count,7)

    def test_blocked_or_mixed_unresolved_cannot_switch_scope(self):
        self.assert_mixed_finding_requires_work('作者确认，仍须补算独立对照')

    def test_mixed_inconsistent_sample_size_cannot_switch_scope(self):
        self.assert_mixed_finding_requires_work('作者确认后请更正表2的样本量与正文不一致')

    def test_mixed_ethics_and_data_rights_cannot_switch_scope(self):
        self.assert_mixed_finding_requires_work('待作者确认，缺少伦理审批且原始数据未经授权')

    def test_mixed_contradictory_citation_cannot_switch_scope(self):
        self.assert_mixed_finding_requires_work('作者本人确认，引用[3]与原文相反')

    def test_blocked_cannot_switch_scope(self):
        self.finding='作者本人确认经费声明'
        self.verdict='BLOCKED'
        panel.review(self.src,self.initial)
        self.revise(self.initial,self.follow)
        with self.assertRaises(panel.ReviewHold):
            panel.complete_same_version(self.follow,self.src,self.last,authorized=True,academic_only=True)
        self.assertEqual(self.worker.call_count,7)
