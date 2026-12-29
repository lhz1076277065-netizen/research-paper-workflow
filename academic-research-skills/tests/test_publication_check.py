import unittest,tempfile,sys,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/research-paper-workflow/scripts'))
import publication_check as P
import source_audit as A
import workflow as W

class Guard(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name).resolve()
        self.paper=self.root/'paper.md'
        self.paper.write_text('Case (Li, 2020). Second (Li, 2020).\nReferences\nLi, A. (2020). Study of waves. Test Journal, 4(1), 1-3. https://doi.org/10.1234/test')
        self.src=self.root/'source.txt'
        self.src.write_text('Test Journal accepts Research Article. Selected special: Ocean. Study of waves. Measured cases are different.')
        self.record=dict(similarity=1,title='Study of waves',authors=['A Li'],publication='Test Journal',year=2020,doi='10.1234/test')
        self.ev=dict(url='https://journal.example/rules',file=P.F.ref(self.src),quote='Test Journal accepts Research Article. Selected special: Ocean.',locator='p1',kind='fulltext',official=True,at=A.now(),reference_id=1,source_id='10.1234/test')
        self.venue=dict(journal='Test Journal',route='regular',collection='none',section='Research',article_type='Research Article',publisher_domain='journal.example',eligibility='open',scope_fit='fit',rules=[self.ev],verdict='verified')
        form=self.root/'form.txt'
        form.write_text('Test Journal Research Article none')
        self.venue['form']=dict(self.venue,at=A.now(),file=P.F.ref(form),selection_confirmed=True)
    def ledger(self):
        spec=dict(paper=W.F.ref(self.paper),offline=False,count=1,ledger=str(self.root/'ledger.json'),cache=str(self.root/'cache'))
        start=dict(v4=dict(publication=spec))
        with patch.object(A,'query',side_effect=lambda r:dict(ref=r,candidates=[self.record],attempts=[dict(at=A.now(),http='200')])) as f:
            p=P.lookup(start)
            f.assert_called_once()
        w={'references':p}
        d=W.C.load(p)
        row=d['rows'][0]
        row.update(identity='verified',identity_note='all fields checked',metadata=self.record,selected=0,author_order_checked=True)
        for c in row['claims']:c.update(status='supported',reason='sample checked',evidence=[self.ev])
        W.P.save(p,d)
        return start,w,d
    def test_dataset_label_keeps_original_and_maps_year_suffix(self):
        plain = 'Li, A. (2020a). Study of waves. Test Journal.'
        raw = '[DATASET] Li, A. (2020b). Study of waves. Test Journal. doi:10.1234/test'
        text = 'One (Li, 2020a). Two (Li, 2020b).\nReferences\n'+plain+'\n'+raw
        _, (article, data) = A.records(text)
        self.assertEqual(data['raw'], raw)
        self.assertEqual(data['authors'], article['authors'])
        self.assertEqual(data['year'], '2020b')
        self.assertEqual([x['text'] for x in data['claims']], ['Two (Li, 2020b).'])
        self.assertFalse(A.coverage(text)['missing'])
        self.assertEqual(A.differences(data, self.record), [])
        self.assertIn('authors', A.differences(data, dict(self.record, authors=['A Wang'])))
        self.assertIn('doi', A.differences(data, dict(self.record, doi='10.1234/other')))
        self.assertTrue(A.coverage(text.replace('Li, 2020b', 'Wu, 2020b'))['missing'])
        self.assertEqual(A.parse(1, raw.replace('[DATASET]', '[OTHER]'), '')['authors'], '[OTHER] Li, A.')

    def test_every_occurrence(self):
        s,w,d=self.ledger()
        self.assertEqual(len(d['rows'][0]['claims']),2)
        self.assertTrue(P.check_ledger(s,w)['clear'])
        d['rows'][0]['claims'].pop()
        W.P.save(w['references'],d)
        with self.assertRaises(ValueError):P.check_ledger(s,w)
    def test_incomplete(self):
        s,w,d=self.ledger()
        d['rows'][0]['claims'][0]['status']='partial'
        W.P.save(w['references'],d)
        self.assertFalse(P.check_ledger(s,w)['clear'])
    def test_changed_original(self):
        s,w,d=self.ledger()
        self.src.write_text('changed')
        with self.assertRaises(ValueError):P.check_ledger(s,w)
    def test_no_abstract_pass(self):
        self.ev['kind']='abstract'
        s,w,d=self.ledger()
        with self.assertRaises(ValueError):P.check_ledger(s,w)
    def test_author_or_doi_mismatch(self):
        self.record['authors']=['A Wang']
        self.record['doi']='10.1111/not'
        s,w,d=self.ledger()
        with self.assertRaises(ValueError):P.check_ledger(s,w)
    def test_special_issue_ineligible(self):
        self.assertTrue(P.venue(self.venue,True))
        self.venue.update(route='special',collection='Ocean',deadline='2038-01-01T00:00:00+00:00',author_evidence=[])
        with self.assertRaises(ValueError):P.venue(self.venue,True)
    def test_selected_wrong_or_stale(self):
        self.venue['form']['collection']='Ocean'
        with self.assertRaises(ValueError):P.venue(self.venue,True)
        self.venue['form'].update(collection='none',at='2000-01-01T00:00:00Z')
        with self.assertRaises(ValueError):P.venue(self.venue,True)
    def test_title_part(self):
        self.assertEqual(A.parse(1,'Li, A. (2021). Study: 1. Methods. Journal','')['title'],'Study: 1. Methods')
    def test_unverified_issue(self):
        self.assertFalse(P.venue(dict(self.venue,verdict='unverified'),True))
    def test_numbered(self):
        self.assertEqual(len(A.records('These [1–2].\nReferences\n[1] First. 2001.\n[2] Second. 2002.')[1][1]['claims']),1)
    def test_full_final_paper_and_special_route(self):
        approval=self.root/'acceptance.txt'
        approval.write_text('accepted abstract, example')
        ev=P.F.ref(approval)
        self.venue.update(route='special',collection='Ocean',deadline='2038-01-01T00:00:00+00:00',author_evidence=[ev],
                          conditions=[dict(requirement='accepted',met=True,evidence=ev)])
        self.venue['form'].update(route='special',collection='Ocean')
        form=self.root/'form.txt'
        form.write_text('Test Journal Research Article Ocean')
        self.venue['form']['file']=P.F.ref(form)
        self.assertTrue(P.venue(self.venue,True))
        self.venue['conditions'][0]['met']=False
        with self.assertRaises(ValueError):P.venue(self.venue,True)
        self.venue['conditions'][0]['met']=True
        self.venue['deadline']='2022-01-01T00:00:00+00:00'
        with self.assertRaises(ValueError):P.venue(self.venue,True)
    def test_no_old_draft_as_final(self):
        old=self.root/'old.md'
        old.write_text('older draft')
        self.assertNotEqual(P.F.ref(old),P.F.ref(self.paper))
        self.assertFalse(P.venue(dict(self.venue,verdict='ineligible'),True))
        self.venue['collection']='ICTRAM 2026'
        with self.assertRaises(ValueError):P.venue(self.venue,True)
    def test_source_belongs_to_another_article(self):
        self.ev.update(source_id='10.1111/other')
        s,w,d=self.ledger()
        with self.assertRaises(ValueError):P.check_ledger(s,w)
    def test_blocked_identity_not_a_pass(self):
        s,w,d=self.ledger()
        d['rows'][0]['identity']='conflict'
        W.P.save(w['references'],d)
        with self.assertRaises(ValueError):P.check_ledger(s,w)
