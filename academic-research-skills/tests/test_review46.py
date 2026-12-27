"""V4.6 review protocol. All logged inputs are synthetic and local."""
import hashlib
import json
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/common/scripts'))
import autonomy, independent as I, panel, phase_control as P, review46 as R, supervision as S

class Review46(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.paper=self.root/'input'/'paper.txt'
        self.paper.parent.mkdir()
        self.paper.write_text('Evidence on a fictional model evaluated on the independent test partition.')
        self.guide=self.root/'SKILL.md'
        self.guide.write_text('Separate demonstration and evaluation reports in this imaginary fixture.')
        P.save(self.paper.parent/'venue.json',dict(journal='Test',type='Article',rules='fixture',
               peers=['one','two'],date='2026-02-03',url='https://example.org/'))

    def trace(self,command,output,exit_code=0):
        folder=self.root/'.receipts-methods'/'demo'
        folder.mkdir(parents=True,exist_ok=True)
        answer=folder/'answer.md'
        answer.write_text('PASS\nExample report')
        log=folder/'events.jsonl'
        events=[dict(type='thread.started',thread_id='test'),
                dict(type='item.completed',item=dict(type='command_execution',id='c',command=command,
                     aggregated_output=output,exit_code=exit_code)),
                dict(type='item.completed',item=dict(type='agent_message',text=answer.read_text())),
                dict(type='turn.completed')]
        log.write_text(''.join(json.dumps(e)+'\n' for e in events))
        P.save(folder.parent/'completed.json',dict(thread='test',log=str(log),log_sha=I.sha(log),
               report=str(answer),digest=I.sha(answer)))
        return S.trace_status(self.root,'methods')

    def test_listing_and_echo_are_not_reading(self):
        for cmd in ['ls SKILL.md input/paper.txt','echo SKILL.md input/paper.txt','pwd']:
            self.assertTrue(self.trace(cmd,'SKILL.md input/paper.txt')['inspection_required'])
        self.assertTrue(self.trace('cat SKILL.md input/paper.txt','')['inspection_required'])

    def test_glob_echo_and_partial_shell(self):
        for cmd,rc in [('cat *.md */*.txt',0),('cat SKILL.md input/paper.txt; wc input/*',1)]:
            t=self.trace(cmd,self.guide.read_text()+'\n'+self.paper.read_text(),rc)
            self.assertFalse(t['inspection_required'])
            self.assertEqual(t['read_evidence']['guide'][0]['sha256'],I.sha(self.guide))
            self.assertEqual(t['read_evidence']['paper'][0]['exit_code'],rc)
            self.assertNotIn('imaginary fixture',str(t))
        self.assertTrue(self.trace('cat *.md */*.txt',self.paper.read_text())['inspection_required'])

    def seat(self,text):
        path=self.root/uuid.uuid4().hex
        path.write_text(text)
        return dict(thread=uuid.uuid4().hex,report=str(path),log=str(path),digest=I.sha(path),verdict=text.splitlines()[0])

    def test_pass_with_author_condition_and_no_invented_major(self):
        seat=self.seat('PASS\n[重大] 作者确认署名责任后再投稿')
        items=R.tasks(dict(editor=seat))
        self.assertTrue(items[0]['mandatory'] and items[0]['author_confirmation'])
        self.assertEqual(items[0]['line'],2)
        self.assertEqual(items,R.tasks(dict(editor=seat)))
        comments=R.tasks(dict(editor=self.seat('REVISE\n[建议] 注明页码')))
        self.assertEqual([x['severity'] for x in comments],['建议',None])
        self.assertEqual(comments[-1]['origin'],'system')
        self.assertNotIn('重大',str(comments))

    def test_selective_pass_old_issue_new_issue_and_binding(self):
        book={}
        original=self.seat('PASS\n[重大] 作者责任未核实')
        issue=R.update_ledger(book,dict(editor=original),{}, {},1)[0]
        pending=R.update_ledger(book,dict(methods=self.seat('PASS')),{}, {},2)
        self.assertEqual(pending,[issue])
        manifest={'paper.txt':I.sha(self.paper)}
        task=dict(issue,response=dict(status='fixed',proof=manifest))
        new=self.seat(f"PASS\n核销 {issue['id']} | fixed | 见本轮稿件第十行声明及独立核对记录\n【一般】 另有新问题")
        target={'editor':[task]}
        good=dict(editor=dict(state='completed',inspection_required=False))
        pending=R.update_ledger(book,dict(editor=new),target,manifest,3,good)
        self.assertEqual([x['issue'] for x in pending],[issue['issue'],'【一般】 另有新问题'])
        self.assertEqual(issue['status'],'awaiting_author')
        self.assertNotIn(issue,R.actionable(pending))
        self.assertEqual(issue['closed_by']['thread'],new['thread'])
        pending=R.update_ledger(book,dict(field=self.seat('PASS')),{}, {'paper.txt':'new'},4)
        self.assertIn(issue,pending)
        self.assertEqual(issue['status'],'reopened')

    def test_no_closure_on_empty_proof_or_reviewer_pass_alone(self):
        for sign,proof in [(True,{}),(True,{'paper.txt':'different'}),(False,{'paper.txt':'same'})]:
            book={}
            issue=R.update_ledger(book,dict(critic=self.seat('REVISE\n[重大] 检查反例')),{}, {},1)[0]
            task=dict(issue,response=dict(status='fixed',proof=proof))
            text=f"PASS\n核销 {issue['id']} | fixed | 核实文件并按两套规则复算" if sign else 'PASS'
            pending=R.update_ledger(book,dict(critic=self.seat(text)),{'critic':[task]},{'paper.txt':'same'},
                2,{'critic':dict(state='completed',inspection_required=False)})
            self.assertEqual(pending,[issue])

    def test_affected_roles_and_unrecognized_paper_change(self):
        self.assertEqual(R.affected({},{'venue.json':'new'}),['editor'])
        self.assertEqual(R.affected({},{'sources/paper':'new'}),['citations'])
        self.assertEqual(set(R.affected({},{'code/result':'new'})),{'methods','replication','field','critic'})
        self.assertEqual(set(R.affected({'paper.txt':'a'},{'paper.txt':'b'})),set(panel.SEATS))
        self.assertEqual(R.affected({'paper.txt':'a'},{'paper.txt':'a'}),[])

    def test_legacy_prompt_is_read_only_compatible(self):
        prompt=panel.prompt('methods')
        digest=hashlib.sha256(prompt.removesuffix(R.PROTOCOL).encode()).hexdigest()
        self.assertTrue(panel.prompt_matches(digest,'methods'))
        self.assertFalse(panel.prompt_matches(digest,'editor'))

    def test_independent_recalculation_separate_from_reading(self):
        for cmd,valid in [('cat input/paper.txt',False),('python verify.py',True)]:
            e=R.read_evidence(self.root,'replication',None,[(2,dict(command=cmd,exit_code=0,aggregated_output='103 216'))])
            self.assertEqual(bool(e['recalculation']),valid)

    def test_submission_checks_reviewer_conditions_even_with_legacy_clear(self):
        seats={role:self.seat('PASS') for role in panel.SEATS}
        seats['editor']=self.seat('PASS\n[重大] 真人作者资格未确认')
        record=dict(first_round=True,seats=seats,clear=True)
        with patch.object(panel,'sealed',return_value=record):
            with self.assertRaisesRegex(ValueError,'审稿或作者条件'):
                panel.verify_submission(self.root,self.paper)

    def test_six_current_never_patched_together(self):
        paths=[self.root/'r1',self.root/'r2']
        for i,p in enumerate(paths):
            p.mkdir()
            ss={role:self.seat('PASS') for role in (list(panel.SEATS) if i==0 else ['field','methods'])}
            if not i:ss['editor']=self.seat('BLOCKED\n[重大] 作者责任')
            P.save(p/'frozen.json',dict(first_round=not i,seats=ss,inputs='test'))
            P.save(p/'snapshot.json',{'paper.txt':I.sha(self.paper)})
            P.save(p/'assignments.json',{})
        with patch.object(panel,'review_chain',return_value=dict(rounds=[str(p) for p in reversed(paths)])),\
             patch.object(S,'trace_status',return_value=dict(state='completed',inspection_required=False)):
            result=R.summarize(paths,self.paper)
            self.assertEqual(result['latest']['passed'],2)
            self.assertEqual(len(result['latest']['unassigned']),4)
            self.assertTrue(result['latest']['round_clear'])
            self.assertFalse(result['six_current_pass'] or result['review_ready'] or result['publication_authorized'])
            self.assertEqual(len(result['author_items']),1)
            self.paper.write_text('changed')
            changed=R.summarize(paths,self.paper)
            self.assertFalse(changed['current_paper_match'])
            self.assertTrue(changed['invalidated'])

    def test_experiment_control_before_writing(self):
        import science46
        plan=dict(kind='quantitative',science={k:k+' scientific example' for k in science46.PLAN})
        self.assertTrue(autonomy.experiment_check(plan,science46.example())['reversal'])
        plan['kind']='qualitative'
        with self.assertRaises(ValueError):autonomy.experiment_check(plan,science46.example())
        qualitative=dict(schema='science-qualitative-1',explanation='example first',rival='competing reason',
                         counterexample='supported caveat',limit='specific evidence')
        self.assertEqual(autonomy.experiment_check(plan,qualitative)['level'],'qualitative')

    def _conductor(self,mixed):
        # Exercise the actual review -> revision -> recheck hand-off without invoking Codex.
        job=self.root/'job'
        state=autonomy.init(job,'test',src=self.paper.parent)
        def fake(folder,prompt,*args,**kwargs):
            logdir=folder.parent/('.receipts-'+folder.name)
            logdir.mkdir(exist_ok=True)
            target=folder/'followup.json'
            report=logdir/'answer.md'
            content='PASS\n'+'Verified local inputs and computed results. '*4
            if folder.name=='editor' and not target.exists():
                content+='\n[重大] 作者本人确认责任和利益冲突'
            if folder.name=='methods' and mixed and not target.exists():
                content+='\n[重大] 分母错误，补算实验'
            if folder.name=='methods' and target.exists():
                content+='\n[一般] 追加对新分母的独立复核'
            report.write_text(content)
            log=logdir/'events.jsonl'
            (logdir/'request.txt').write_text(prompt)
            tid=uuid.uuid4().hex
            events=[dict(type='thread.started',thread_id=tid),
                    dict(type='item.completed',item=dict(type='agent_message',text=content)),dict(type='turn.completed')]
            log.write_text(''.join(json.dumps(e)+'\n' for e in events))
            started=2 if target.exists() else 0
            receipt=dict(thread=tid,prompt=I.sha(logdir/'request.txt'),report=str(report),digest=I.sha(report),
                         started=started,ended=started+1,log=str(log),log_sha=I.sha(log))
            P.save(logdir/'completed.json',receipt)
            return receipt
        with patch.object(I,'child',side_effect=fake),patch('native_dispatch.panel_boundary',return_value=dict(synthetic=True)):
            autonomy.step(job,state)
            if not mixed:
                self.assertEqual(state['status'],'awaiting_author')
                self.assertEqual(state['stage'],'stopped')
                self.assertEqual(len(state['author_pending']),1)
                self.assertEqual(len(state['unresolved']),1)
                return
            self.assertEqual(state['stage'],'revision')
            self.assertEqual(len(state['unresolved']),2)
            revision=job/'revision1'
            revision.mkdir()
            autonomy.ensurecopy(job/'snapshot',revision/'snapshot')
            import zipfile
            with zipfile.ZipFile(revision/'snapshot/paper.docx','w') as z:
                z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:r><w:t>'+self.paper.read_text()+'</w:t></w:r></w:p></w:document>')
            P.save(revision/'changes.json',[dict(id=P.load(job/'round1/issues.json')[0]['id'],status='fixed',
                    reason='Denominator corrected',evidence=['snapshot/paper.docx'])])
            with patch.object(autonomy,'worker',return_value=revision):
                autonomy.step(job,state)
            self.assertEqual(state['stage'],'recheck')
            autonomy.step(job,state)
            self.assertEqual(state['stage'],'revision')
            self.assertEqual(len(state['unresolved']),3)
            self.assertEqual(len(panel.review_chain(job/'recheck1')['threads']),7)
            self.assertEqual(list(P.load(job/'recheck1/frozen.json')['seats']),['methods'])
            self.assertFalse(P.load(job/'recheck1/frozen.json')['clear'])
            self.assertTrue(P.load(job/'recheck1/frozen.json')['round_clear'])
            self.assertEqual(len(state['author_pending']),1)
            self.assertNotEqual(state.get('status'),'candidate_only')

    def test_live_conductor_preserves_new_and_unresolved_conditions(self):
        self._conductor(True)

    def test_author_only_stops_before_revision(self):
        self._conductor(False)

    def test_budget_is_durable_and_shared_by_siblings(self):
        src=self.paper.parent
        folder=self.root/'case'
        a=folder/'panel-1'
        panel.reserve(src,a,None)
        panel.reserve(src,a,None)
        with self.assertRaises(panel.ReviewHold):panel.reserve(src,folder/'renamed',None)
        a.mkdir();P.save(a/'frozen.json',{})
        for n in (1,2):
            target={'methods':[{'issue':'统计分母错误'+str(n)}]}
            other=folder/f'check{n}'
            panel.reserve(src,other,target)
            other.mkdir();P.save(other/'frozen.json',{})
        with self.assertRaises(panel.ReviewHold):panel.reserve(src,folder/'check3',{'field':['new']})
        self.assertEqual(len(P.load(folder/'.rpw-review-budget.json')),3)

    def test_unresolved_and_author_only_cannot_trigger_recheck(self):
        self.assertFalse(R.has_work([{'issue':'作者本人批准'}]))
        self.assertFalse(R.has_work([{'issue':'缺对照','response':{'status':'open'}}]))
        self.assertTrue(R.has_work([{'issue':'作者确认且需要补实验'}]))
        self.assertTrue(R.has_work([{'issue':'核对被引作者与 DOI'}]))
        self.assertFalse(R.has_work([{'issue':'建议','mandatory':False}]))

    def test_legacy_nested_round_counts_before_any_new_work(self):
        for name in ('rounds','blind'):
            case=self.root/name/'study'
            d=case/name/'panel1'
            d.mkdir(parents=True)
            P.save(case/'autonomy.json',{})
            P.save(d/'snapshot.json',{})
            P.save(d/'frozen.json',dict(first_round=True,seats={}))
            with patch.object(I,'child') as child:
                with self.assertRaises(panel.ReviewHold):
                    panel.review(self.paper.parent,case/'different'/'panel2')
                child.assert_not_called()
