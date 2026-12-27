"""Offline fixtures only. No provider, model or live project is needed."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/common/scripts'))
import review_status as status


class ReviewInventory(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base=Path(t.name).resolve()
        self.paper=self.base/'current.docx'
        self.paper.write_bytes(b'paper')
        self.folder=self.base/'panel'
        self.folder.mkdir()
        self.spec={'paper':str(self.paper),'rounds':[str(self.folder)]}
        self.save(self.folder/'snapshot.json',{'paper.docx':status.digest(self.paper)})

    def save(self,path,value):
        path.write_text(json.dumps(value))

    def seat(self,role):
        rec=self.folder/('.receipts-'+role)
        out=rec/'attempt';out.mkdir(parents=True)
        inp=self.folder/role/'input';inp.mkdir(parents=True)
        (inp/'paper.docx').write_bytes(self.paper.read_bytes())
        rep=out/'answer.md';rep.write_text('PASS\n[重大] 实际贡献需核实')
        req=out/'request.txt';req.write_text('request')
        log=out/'events.jsonl'
        log.write_text(json.dumps(dict(type='thread.started',thread_id=role))+'\n'+
                       json.dumps(dict(type='item.completed',item=dict(type='agent_message',text=rep.read_text())))+
                       '\n{"type":"turn.completed"}\n')
        meta=dict(thread=role,report=str(rep),digest=status.digest(rep),log=str(log),
                  log_sha=status.digest(log),prompt=status.digest(req))
        self.save(rec/'completed.json',meta)
        return dict(meta,verdict='PASS')

    def run_status(self):
        return status.inspect({'a':self.spec})['a']

    def test_partial_no_write(self):
        self.seat('editor')
        def snapshot():
            return {str(p):status.digest(p) for p in self.base.rglob('*') if p.is_file()}
        before=snapshot()
        row=self.run_status()
        self.assertEqual(before,snapshot())
        self.assertEqual(row['review_status'],'incomplete')
        self.assertEqual(row['completed'],1)
        self.assertEqual(len(row['rounds'][0]['missing']),5)

    def test_full_votes_do_not_authorize_submission(self):
        seats={role:self.seat(role) for role in status.ROLES}
        self.save(self.folder/'frozen.json',dict(inputs=status.digest(self.folder/'snapshot.json'),
                                                first_round=True,seats=seats))
        row=self.run_status()
        self.assertEqual(row['review_status'],'revision_required')
        self.assertEqual(row['rounds'][0]['mandatory_findings'],6)
        self.assertFalse(row['publication_authorized'])
        self.assertTrue(row['rounds'][0]['seats']['editor']['findings'])
        self.paper.write_bytes(b'revised')
        self.assertEqual(self.run_status()['review_status'],'changed_after_review')

    def test_targeted_and_duplicate(self):
        seat=self.seat('field')
        self.save(self.folder/'assignments.json',{'field':['check']})
        self.save(self.folder/'frozen.json',dict(inputs=status.digest(self.folder/'snapshot.json'),
                                                first_round=False,assignments_sha256=status.digest(self.folder/'assignments.json'),seats={'field':seat}))
        self.assertEqual(self.run_status()['review_status'],'targeted_only')
        result=status.inspect({'a':self.spec,'b':self.spec})
        self.assertTrue(all(x['review_status']=='unverified' for x in result.values()))

    def test_replaced_report_and_missing_input(self):
        a=self.seat('methods')
        Path(a['report']).write_text('REVISE')
        self.assertEqual(self.run_status()['review_status'],'unverified')
        self.assertEqual(status.inspect({'bad':{}})['bad']['review_status'],'unverified')
