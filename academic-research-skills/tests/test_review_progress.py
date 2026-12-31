"""Offline regression tests for signed opinions and one explicit interrupted attempt."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/common/scripts'))
import independent
import panel
import review46
import review_status
import seat_recovery
import workflow
import test_review_status


class Progress(unittest.TestCase):
    def test_same_version_only_and_never_clearance(self):
        fixture=test_review_status.ReviewInventory()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        word=review_status.digest(fixture.paper)
        seats={}
        for role in review_status.ROLES:
            row=fixture.seat(role)
            body=f'REVISE\n全稿复核 | {word}\n[一般] 作者本人确认署名\n[建议] 改标题\n学术整稿判定 | PASS | 核验本席全部实证'
            report,log=Path(row['report']),Path(row['log'])
            report.write_text(body)
            events=[json.loads(line) for line in log.read_text().splitlines()]
            events[1]['item']['text']=body
            log.write_text(''.join(json.dumps(x)+'\n' for x in events))
            row.update(digest=review_status.digest(report),log_sha=review_status.digest(log),verdict='REVISE')
            fixture.save(report.parents[1]/'completed.json',row)
            seats[role]=row
        fixture.save(fixture.folder/'frozen.json',dict(inputs=review_status.digest(fixture.folder/'snapshot.json'),
                                                      first_round=True,seats=seats))
        out=fixture.run_status()
        self.assertEqual(out['academic_passed'],6)
        self.assertEqual(len(out['current_findings']['author_only']),6)
        self.assertEqual(len(out['current_findings']['suggestions']),6)
        self.assertFalse(out['current_findings']['actionable'])
        self.assertEqual(out['review_status'],'revision_required')
        self.assertFalse(out['publication_authorized'])
        duplicate=review_status.inspect({'a':fixture.spec,'b':fixture.spec})
        self.assertTrue(all('academic_votes' not in r for r in duplicate.values()))
        fixture.paper.write_text('changed')
        self.assertNotIn('academic_votes',fixture.run_status())

    def test_academic_decision_is_separate_from_trailing_declarations(self):
        word='d'*64
        body='REVISE\n全稿复核 | '+word+'\n学术整稿判定 | REVISE | 方法需重验'
        status='\n\n投稿资格 | BLOCKED | 暂未取得出版许可'
        author='\n\n本人声明条件 | 作者确认 | 尚缺作者签字'
        for suffix in (status,author,status+author):
            self.assertEqual(review46.academic_vote(body+suffix,word),'REVISE')
        self.assertEqual(review46.academic_vote(body.replace('REVISE |','PASS |')+status,word),'PASS')
        self.assertTrue(review46.conflicting_vote(body.replace('REVISE','PASS')+status,word))
        for suffix in (status+status,status+'\n其他结论',author+status,
                       status+'\n学术整稿判定 | PASS | 另一次判断',author+' | PASS'):
            self.assertEqual(review46.academic_vote(body+suffix,word),'unknown')

    def test_attribution(self):
        word='a'*64
        mark='学术整稿判定 | REVISE |'
        for line in [mark+' Evidence','**'+mark+'** Evidence','**'+mark+' Evidence**']:
            self.assertEqual(review46.academic_vote(word+'\n'+line,word),'REVISE')
        for body in [word,word+'\n'+mark,'b'*64+'\n'+mark+' Evidence',
                     word+'\n'+mark+' Evidence\n'+mark+' More',
                     word+'\n全稿复核 | '+'b'*64+'\n'+mark+' Evidence',
                     word+'\n'+mark+' PASS',word+'\n'+mark+' Evidence\nPostscript']:
            self.assertEqual(review46.academic_vote(body,word),'unknown')


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.scope=Path(tmp.name).resolve()
        self.root=self.scope/'panel'
        self.src=self.scope/'files'
        self.src.mkdir()
        (self.src/'paper.docx').write_text('synthetic')
        snapshot=panel.manifest(self.src)
        self.root.mkdir()
        (self.root/'snapshot.json').write_text(json.dumps(snapshot))
        for role in panel.SEATS:
            folder=self.root/role/'input'
            folder.mkdir(parents=True)
            (folder/'paper.docx').write_text('synthetic')
        self.logs=self.root/'.receipts-citations'
        self.old=self.logs/('a'*32)
        self.old.mkdir(parents=True)
        (self.old/'process.json').write_text(json.dumps(dict(pid=123)))
        (self.old/'request.txt').write_text('original prompt')
        (self.old/'answer.md').write_text('')
        self.events=self.old/'events.jsonl'
        self.events.write_text('{"type":"thread.started","thread_id":"prior"}\n{"type":"error","message":"Reconnecting..."}\n')
        self.book=self.scope/'.rpw-review-budget.json'
        proof=hashlib.sha256(json.dumps([snapshot,None],sort_keys=True).encode()).hexdigest()
        self.book.write_text(json.dumps({str(self.root):dict(kind='full',proof=proof,roles=list(panel.SEATS))}))
        self.args=['recover-seat','citations','--panel-root',str(self.root),'--attempt',self.old.name,'--snapshot',str(self.src)]
        self.pid=self.enterContext(patch.object(os,'kill',side_effect=ProcessLookupError))
        self.enterContext(patch.object(panel,'prompt',return_value='original prompt'))

    def attempt(self,execute=True):
        return workflow.main(workflow.parse(self.args+(['--execute'] if execute else [])))

    def test_dry_run_and_one_explicit_call(self):
        before=panel.manifest(self.scope)
        with patch.object(independent,'child') as worker:
            self.assertFalse(self.attempt(False)['dispatch'])
            self.assertEqual(before,panel.manifest(self.scope))
            worker.assert_not_called()
            def synthetic(folder,prompt,*,retry,**kwargs):
                self.assertEqual(folder,self.root/'citations')
                self.assertEqual(retry(self.logs)['thread'],'prior')
                other=self.logs/('b'*32)
                other.mkdir()
                (other/'process.json').write_text('{}')
                return dict(thread='new')
            worker.side_effect=synthetic
            self.assertTrue(self.attempt()['dispatch'])
            with self.assertRaises(ValueError):self.attempt()
            self.assertEqual(worker.call_count,1)
        self.assertEqual(before['.rpw-review-budget.json'],independent.sha(self.book))
        self.assertFalse((self.root/'frozen.json').exists())

    def test_ambiguous_active_changed_and_completed_attempts(self):
        with patch.object(independent,'child') as worker:
            self.pid.side_effect=None
            with self.assertRaises(ValueError):self.attempt()
            self.pid.side_effect=ProcessLookupError
            for file,data in [(self.scope/'PAUSE',''),(self.src/'extra','extra'),(self.logs/'completed.json','{}'),
                              (self.old/'answer.md','answer'),(self.old/'request.txt','replacement'),
                              (self.events,self.events.read_text()+'{"type":"turn.completed"}\n'),
                              (self.events,'{"type":"turn.started"}\n')]:
                old=file.read_bytes() if file.exists() else None
                file.write_text(data)
                with self.assertRaises(ValueError):self.attempt()
                if old is None:file.unlink()
                else:file.write_bytes(old)
            worker.assert_not_called()
