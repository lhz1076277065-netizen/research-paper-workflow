"""Isolated, synthetic six-seat revisions. No provider calls or user projects."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/common/scripts'))
import test_flow462, test_review_extension
import autonomy, independent as I, panel, phase_control as P, review46, review_status, workflow


class BlindRevision(unittest.TestCase):
    def setUp(self):
        case=self.case=test_review_extension.ReviewExtension()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.paper=case.src/'paper.docx'
        self.manifest=case.root/'blind-request.json'
        case.answer.write_text('我授权对修订稿额外进行一次六席独立整稿盲审，暂不投稿。')
        self.revise_again=False
        self.interrupt=None
        synthetic=case.worker.side_effect

        def blind_seat(folder,*args,**kwargs):
            if folder.name==self.interrupt:
                raise OSError('simulated interruption before the seat started')
            receipt=synthetic(folder,*args,**kwargs)
            if folder.parent==case.initial:
                return receipt
            # Simulate independent verdicts, including a fresh actionable problem
            # when a second revision is needed. Keep the terminal event in sync.
            issue=self.revise_again and folder.name=='methods'
            vote='REVISE' if issue else 'PASS'
            report=Path(receipt['report'])
            body=vote+'\n'+'Independent local examination of the revised evidence. '*4
            if issue:body+='\n[重大] 结果分母错误，需要补算独立对照。'
            if folder.name=='replication':body+='\nnegative control 107 213'
            body+='\n全稿复核 | '+I.sha(folder/'input/paper.docx')
            body+='\n学术整稿判定 | '+vote+' | 独立核查了本轮估计量和适用范围'
            report.write_text(body)
            log=Path(receipt['log'])
            events=[json.loads(row) for row in log.read_text().splitlines()]
            events[-2]['item']['text']=body
            log.write_text(''.join(json.dumps(event)+'\n' for event in events))
            receipt.update(digest=I.sha(report),log_sha=I.sha(log))
            P.save(report.parent/'completed.json',receipt)
            return receipt

        case.worker.side_effect=blind_seat

    def prepare(self,*,changed=True,clear=False):
        case=self.case
        if clear:case.academic_votes[case.initial]={}
        panel.review(case.src,case.initial)
        if changed:self.revise()
        self.bind(case.initial)

    def revise(self,version=2):
        test_flow462.GeneralWorkflow().make_paper(self.case.src,
            'Revised estimates use the independently verified denominator with controls. Version '+str(version))

    def bind(self,parent,**changes):
        request=self.case.request(parent)
        request.update(word_sha256=I.sha(self.paper),reason='复算依照独立对照修订分母，核查所有主要估计和图表。')
        request.update(changes)
        P.save(self.manifest,request)

    def review(self,*,execute=False,parent=None,destination=None):
        case=self.case
        args=['blind-revision','--root',str(case.root),'--panel-root',str(parent or case.initial),
              '--destination',str(destination or case.follow),'--snapshot',str(case.src),
              '--manifest',str(self.manifest)]
        if execute:args.append('--execute')
        return workflow.main(workflow.parse(args))

    def test_preview_is_read_only_and_execution_cannot_clear_submission(self):
        self.prepare()
        case=self.case
        before=panel.manifest(case.root)
        preview=self.review()
        self.assertFalse(preview['dispatch'] or preview['publication_authorized'])
        self.assertTrue(preview['academic_only'])
        self.assertEqual(case.worker.call_count,6)
        self.assertEqual(before,panel.manifest(case.root))
        original=panel.manifest(case.initial)
        result=self.review(execute=True)
        self.assertTrue(result['dispatch'] and result['academic_only'])
        self.assertFalse(result['publication_authorized'])
        self.assertEqual(case.worker.call_count,12)
        self.assertEqual(original,panel.manifest(case.initial))
        self.assertFalse((case.follow/'assignments.json').exists())
        self.assertFalse(any(case.follow.glob('*/followup.json')))
        seats=P.load(case.follow/'frozen.json')['seats']
        self.assertEqual(set(seats),set(panel.SEATS))
        self.assertTrue(all(s['verdict']=='PASS' for s in seats.values()))
        rounds=[str(case.initial),str(case.follow)]
        history=review_status.inspect({'one':dict(paper=str(self.paper),rounds=rounds)})['one']
        self.assertEqual(history['review_status'],'academic_only')
        self.assertEqual(history['academic_passed'],6)
        summary=review46.summarize(rounds,self.paper)
        self.assertFalse(summary['review_ready'] or summary['six_current_pass'])
        self.assertTrue(summary['unresolved'])
        with self.assertRaises(ValueError):panel.verify_submission(case.follow,self.paper)
        self.assertFalse(self.review(execute=True)['dispatch'])
        self.assertEqual(case.worker.call_count,12)

    def test_missing_scope_markers_cannot_turn_extra_panel_into_first_review(self):
        self.prepare()
        self.review(execute=True)
        folder=self.case.follow
        record=P.load(folder/'frozen.json')
        record.pop('academic_only')
        record.pop('blind_grant')
        record['clear']=True
        P.save(folder/'frozen.json',record)
        with self.assertRaises(ValueError):panel.verify_submission(folder,self.paper)

    def test_requires_explicit_grant_and_exact_project_version_and_parent(self):
        self.prepare()
        case=self.case
        for changes in (dict(project='other'),dict(quote='unrelated'),dict(sha256='0'*64),
                        dict(word_sha256='0'*64),dict(parent_sha256='0'*64),dict(reason='ok'),
                        dict(additional=0),dict(additional=True),dict(additional=1.5)):
            with self.subTest(changes=changes):
                self.bind(case.initial,**changes)
                with self.assertRaises(ValueError):self.review(execute=True)
        for text in ('请继续完善稿件。','仅允许定向复审，不授权新的六席整稿盲审。'):
            with self.subTest(authorization=text):
                case.answer.write_text(text)
                self.bind(case.initial)
                with self.assertRaises(ValueError):self.review(execute=True)
        self.assertEqual(case.worker.call_count,6)
        self.assertFalse(case.follow.exists())

    def test_explicit_denial_is_not_a_grant(self):
        self.prepare()
        self.case.answer.write_text('我不授权追加六席独立整稿盲审。')
        self.bind(self.case.initial)
        with self.assertRaises(ValueError):self.review(execute=True)
        self.assertEqual(self.case.worker.call_count,6)

    def test_first_request_cannot_exceed_explicit_one_round_limit(self):
        self.prepare()
        self.bind(self.case.initial,additional=2)
        with self.assertRaises(ValueError):self.review(execute=True)
        self.assertEqual(self.case.worker.call_count,6)

    def test_unchanged_word_rejected_even_if_support_changes(self):
        self.prepare(changed=False)
        support=self.case.src/'support'
        support.mkdir()
        (support/'note.txt').write_text('Supplementary note')
        with self.assertRaises(ValueError):self.review(execute=True)
        self.assertEqual(self.case.worker.call_count,6)

    def test_no_scientific_problem_no_dispatch(self):
        self.prepare(clear=True)
        with self.assertRaises(ValueError):self.review(execute=True)
        self.assertEqual(self.case.worker.call_count,6)

    def test_destination_in_another_project_or_paused_project_is_rejected(self):
        self.prepare()
        case=self.case
        other=case.root.parent/'other'
        autonomy.init(other,'Another independent paper')
        with self.assertRaises(ValueError):self.review(execute=True,destination=other/'review')
        self.assertFalse((other/'review').exists())
        (case.root/'PAUSE').touch()
        with self.assertRaises(ValueError):self.review(execute=True)
        self.assertEqual(case.worker.call_count,6)

    def test_interrupt_resumes_missing_seat_only_and_budget_cannot_restart(self):
        self.prepare()
        case=self.case
        self.revise_again=True
        self.interrupt='editor'
        with self.assertRaises(ValueError):self.review(execute=True)
        self.assertFalse((case.follow/'frozen.json').exists())
        reservation=I.sha(case.record)
        self.assertEqual(len(list(case.follow.glob('.receipts-*/completed.json'))),5)
        retained={path:I.sha(path) for path in case.follow.glob('.receipts-*/completed.json')}
        self.interrupt=None
        with self.assertRaises(ValueError):self.review(execute=True,destination=case.last)
        result=self.review(execute=True)
        self.assertTrue(result['academic_only'])
        self.assertEqual(I.sha(case.record),reservation)
        self.assertEqual(case.worker.call_count,13)
        self.assertEqual(case.worker.call_args.args[0].name,'editor')
        self.assertEqual({path:I.sha(path) for path in retained},retained)
        with self.assertRaises(ValueError):self.review(execute=True,destination=case.last)
        self.revise(version=3)
        self.bind(case.follow)
        with self.assertRaises(ValueError):
            self.review(execute=True,parent=case.follow,destination=case.last)
        self.assertEqual(case.worker.call_count,13)

    def test_two_authorized_revisions_chain_only_from_latest_and_stop_at_two(self):
        self.prepare()
        case=self.case
        case.answer.write_text('我授权对修订稿额外进行两次六席独立整稿盲审，暂不投稿。')
        self.revise_again=True
        self.bind(case.initial,additional=2)
        self.review(execute=True)
        self.revise(version=3)
        self.bind(case.initial,additional=2)
        with self.assertRaises(ValueError):self.review(execute=True,destination=case.last)
        self.bind(case.follow,additional=2)
        result=self.review(execute=True,parent=case.follow,destination=case.last)
        self.assertTrue(result['dispatch'] and result['academic_only'])
        self.revise(version=4)
        self.bind(case.last,additional=2)
        with self.assertRaises(ValueError):
            self.review(execute=True,parent=case.last,destination=case.end)
        self.assertEqual(case.worker.call_count,18)
