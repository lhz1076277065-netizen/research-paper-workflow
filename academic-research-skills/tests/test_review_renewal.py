"""Offline, bounded extensions of an existing, explicitly continuing grant."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/common/scripts'))
import test_review_extension
import independent as I, panel, phase_control as P


class ReviewRenewal(unittest.TestCase):
    def setUp(self):
        case=self.case=test_review_extension.ReviewExtension()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.finding='请补算独立对照和置信区间'
        self.evidence=case.root/'calculation-1.txt'
        case.answer.write_text('请继续增加审稿额度直至达成全部目标')
        synthetic=case.worker.side_effect

        def reviewer(folder,*args,**kwargs):
            receipt=synthetic(folder,*args,**kwargs)
            if folder.parent not in (case.last,case.end) or folder.name!='methods':
                return receipt
            # Preserve the actual signature for the preceding fix and add one
            # distinct remaining issue. The event and the signed report agree.
            number=int(folder.parent.name.removeprefix('recheck'))
            report=Path(receipt['report'])
            body=report.read_text().replace('PASS','REVISE')+f'\n[一般] 表{number} {self.finding}'
            report.write_text(body)
            log=Path(receipt['log'])
            events=[json.loads(line) for line in log.read_text().splitlines()]
            events[-2]['item']['text']=body
            log.write_text(''.join(json.dumps(event)+'\n' for event in events))
            receipt.update(digest=I.sha(report),log_sha=I.sha(log),started=number*2,ended=number*2+1)
            P.save(report.parent/'completed.json',receipt)
            return receipt

        case.worker.side_effect=reviewer
        panel.review(case.src,case.initial)
        case.revise(case.initial,case.follow)
        case.revise(case.follow,case.last)

    def grant(self,*,consume=True):
        case=self.case
        entry=panel.extend_review(case.root,case.last,case.request(case.last))
        self.assertEqual(entry['followup_limit'],3)
        if consume:case.revise(case.last,case.end)
        self.evidence.write_text('Independent control resampled. Difference 0.34, confidence interval [0.22, 0.46].')

    def renew(self,parent=None,**changes):
        case=self.case
        parent=parent or case.end
        request=dict(case.request(parent),renew=True,evidence=self.evidence.name,evidence_sha256=I.sha(self.evidence))
        request.update(changes)
        return panel.extend_review(case.root,parent,request)

    def test_renew_once_per_exhausted_round_and_distinct_evidence(self):
        case=self.case
        self.grant()
        parent=case.end
        before=I.sha(case.record)
        new=self.renew()
        self.assertEqual(new['followup_limit'],4)
        self.assertFalse(new['dispatch'] or new['publication_authorized'] or new['reused'])
        again=self.renew()
        self.assertTrue(again['reused'])
        self.assertEqual(again['receipt'],new['receipt'])
        self.assertEqual(panel.followup_limit(case.root),4)
        self.assertEqual(I.sha(case.record),before)
        case.end=case.root/'recheck4'
        case.revise(parent,case.end)
        with self.assertRaises(ValueError):self.renew()
        original=self.evidence
        self.evidence=case.root/'calculation-2.txt'
        self.evidence.write_bytes(original.read_bytes())
        with self.assertRaises(ValueError):self.renew()
        self.evidence.write_text('Independent held-out control. Difference 0.37, confidence interval [0.32, 0.42].')
        self.assertEqual(self.renew()['followup_limit'],5)

    def test_unspent_grant_cannot_be_renewed(self):
        self.grant(consume=False)
        with self.assertRaises(ValueError):self.renew(self.case.last)

    def test_an_outstanding_reservation_is_not_completed_work(self):
        case=self.case
        self.grant(consume=False)
        case.worker.side_effect=OSError('simulated interruption before the seat started')
        with self.assertRaisesRegex(ValueError,'未收齐'):
            case.revise(case.last,case.end)
        self.assertFalse((case.end/'frozen.json').exists())
        with self.assertRaises(ValueError):self.renew(case.last)

    def test_one_time_authorization_does_not_continue(self):
        self.case.answer.write_text('同意本篇追加一次复审。')
        self.grant()
        with self.assertRaises(ValueError):self.renew()

    def test_grant_without_continuation_condition_is_not_recurring(self):
        self.case.answer.write_text('请增加审稿额度。')
        self.grant()
        with self.assertRaises(ValueError):self.renew()

    def test_revoked_source_cannot_be_used_again(self):
        self.grant()
        self.case.answer.write_text('请继续增加审稿额度直至达成全部目标。撤销上述授权。')
        with self.assertRaises(ValueError):self.renew()

    def test_denied_or_revoked_authorization(self):
        for text in ('请不要继续增加审稿额度直至达成全部目标',
                     '请继续增加审稿额度直至达成全部目标。撤销上述授权。'):
            with self.subTest(quote=text):
                self.case.answer.write_text(text)
                self.evidence.write_text('A recalculated control estimate of 0.23 was recorded.')
                with self.assertRaises(ValueError):self.renew(self.case.last)

    def test_extra_slots_wrong_digest_or_previously_reviewed_material_rejected(self):
        self.grant()
        old=self.case.end/'methods/input/paper.docx'
        for changes in (dict(additional=2),dict(evidence_sha256='0'*64),
                        dict(evidence='../other.txt'),dict(evidence=str(old.relative_to(self.case.root)),
                                                           evidence_sha256=I.sha(old))):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):self.renew(**changes)
        self.assertEqual(panel.followup_limit(self.case.root),3)

    def test_only_author_facts_remaining(self):
        self.finding='仅需作者本人确认署名与真实贡献'
        self.grant()
        with self.assertRaises(ValueError):self.renew()
