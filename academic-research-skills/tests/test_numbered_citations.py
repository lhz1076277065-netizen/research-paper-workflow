"""Direct Word and offline ledger checks for numbered references. No network or private fixtures."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from xml.sax.saxutils import escape
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/research-paper-workflow/scripts'))
import source_audit as A
import citation46 as Q
import publication_check as P
import delivery46 as D


class Numbered(unittest.TestCase):
    article='de Souza A-K, Choi DB, et al. Which waves? A comparison. J Waves. 2023;7(1):16–29. doi: 10.1234/waves.'
    dataset='Ocean Council. Measurements for 2019; 2020 [cited 2026 Jan 2]. Database: Archive. https://doi.org/10.1234/data'
    thesis='Lee J. Interpreting waves [dissertation]. Coast City: West College; 2021. Available from: https://example.org/s'
    body='A result [1–3] was compared [1]. A separate result [1, 3].'
    refs='1. '+article+'\n2. '+dataset+'\n3. '+thesis
    text=body+'\nReferences\n'+refs+'\nSupporting information\nS1 File. Extra notes. doi: 10.1234/other.'

    def test_direct_docx_and_per_occurrence_ledger(self):
        with tempfile.TemporaryDirectory() as d:
            paper=Path(d)/'paper.docx'
            xml=''.join('<w:p><w:r><w:t>'+escape(s)+'</w:t></w:r></w:p>' for s in self.text.splitlines())
            with zipfile.ZipFile(paper,'w') as z:
                z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'+xml+'</w:document>')
            text=A.extract(paper)
            body,rows=A.records(text)
            self.assertEqual(body,self.body+'\n')
            self.assertEqual([r['raw'] for r in rows],[self.article,self.dataset,self.thesis])
            self.assertEqual([r['title'] for r in rows],['Which waves? A comparison','Measurements for 2019','Interpreting waves'])
            self.assertEqual([r['year'] for r in rows],['2023','2020','2021'])
            self.assertEqual([r['doi'] for r in rows],['10.1234/waves','10.1234/data',''])
            self.assertEqual(A.coverage(text),dict(count=3,missing=[],ambiguous=[],uncited=[],appendix_dois=['10.1234/other']))
            self.assertEqual([len(r['claims']) for r in rows],[3,1,2])
            self.assertEqual([c['column'] for c in rows[0]['claims']],[i+1 for i,ch in enumerate(body) if ch=='['])
            ledger=Path(d)/'references.json'
            spec=dict(paper=P.F.ref(paper),count=3,offline=True,ledger=str(ledger),cache=str(Path(d)/'cache'))
            start=dict(v4=dict(publication=spec))
            P.lookup(start)
            data=json.loads(ledger.read_text())
            self.assertEqual(data['paper'],P.F.ref(paper))
            for row in data['rows']:
                row['identity_note']='awaiting evidence'
                for c in row['claims']:c['reason']='still unverified'
            work={'references':str(ledger)}
            ledger.write_text(json.dumps(data))
            self.assertFalse(P.check_ledger(start,work)['clear'])
            row=data['rows'][0]
            first,second=row['claims'][:2]
            self.assertNotEqual(Q.anchor(row,first),Q.anchor(row,second))
            second['column']=first['column']
            ledger.write_text(json.dumps(data))
            with self.assertRaises(ValueError):P.check_ledger(start,work)

    def test_author_identity_and_doi(self):
        _,(article,dataset,_)=A.records(self.text)
        authors=['Ana-Kate de Souza','Choi, Daniel B.','Lisa Brown']
        record=dict(authors=authors,title='Which waves? A comparison',year=2023,publication='J Waves',doi='10.1234/waves')
        self.assertEqual(A.differences(article,record),[])
        for changed in (authors[:2],authors[::-1],['Ana-Kate de Souza','David A. Choi','Lisa Brown']):
            self.assertIn('authors',A.differences(article,dict(record,authors=changed)))
        for key,bad in [('title','Other study'),('doi','10.1234/different'),('year',2022)]:
            self.assertIn(key,A.differences(article,dict(record,**{key:bad})))
        self.assertEqual(A.differences(dataset,dict(authors=['Ocean Council'],title='Measurements for 2019',
                         year=2020,publication='Archive',doi='10.1234/data')),[])

    def test_numbering_and_missing_or_ambiguous_markers(self):
        for bad in ('1. ','4. ',''):
            with self.assertRaises(A.NumberingError):A.records(self.text.replace('2. '+self.dataset,bad+self.dataset))
        for bad in ('[0]','[4]','[3–1]','[1,]','[1 2]'):
            self.assertTrue(A.coverage(self.text.replace('[1–3]',bad))['missing'])
        self.assertEqual(A.coverage(self.text.replace('[1–3]','[1]'))['uncited'],[2])
        self.assertTrue(A.coverage(self.text.replace('[1–3]','[1–3, 2]'))['ambiguous'])
        self.assertTrue(A.coverage(self.text.replace('3. '+self.thesis,''))['missing'])

    def test_year_after_venue_and_question_title(self):
        text='Summary [1,2].\nReferences\n[1] Lee T. How many? Waves. 2022;4:9.\n[2] Lee T. Survey in 2017. University Press. 2020. pp. 1–2.\n## Supplementary information\nNotes'
        _,(a,b)=A.records(text)
        self.assertEqual((a['title'],a['year']),('How many?','2022'))
        self.assertEqual((b['title'],b['year']),('Survey in 2017','2020'))
        self.assertNotIn('Notes',b['raw'])

    def test_preserve_author_year(self):
        text='Lee (2020).\nReferences\n1. Lee, T. (2020). Waves. Test Journal. 2022;4:9.'
        _,(row,)=A.records(text)
        self.assertEqual((row['authors'],row['title'],row['year']),('Lee, T.','Waves','2020'))
        self.assertEqual(row['claims'],[dict(line=1,text='Lee (2020).')])

    def test_offline_reconciliation_preserves_old_scope_and_checks_columns(self):
        def start(n):
            return dict(started_ns=n,id=str(n),v4=dict(publication=dict(offline=n==1,verification='4.6')))
        def book(identity,claim):
            row=dict(id=1,raw=self.article,proof=[],identity=identity,claims=[claim])
            return dict(paper=dict(sha256='same'),rows=[row])
        a=dict(status='unverified',line=3,text='First [1].')
        b=dict(a,status='supported')
        def covered():
            return D.covered_offline(start(1),book('unverified',a),start(2),book('verified',b))
        self.assertTrue(covered())
        b['text']='Second [1].'
        self.assertFalse(covered())
        b.update(text=a['text'],column=7)
        self.assertFalse(covered())
        a['column']=7
        self.assertTrue(covered())
        b['column']=18
        self.assertFalse(covered())

    def test_historical_native_inputs_remain_verifiable(self):
        import native_dispatch as N
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            paper=root/'paper.txt'
            paper.write_text(self.text)
            old=root/'previous'
            new=root/'current'
            old.mkdir()
            new.mkdir()
            legacy=N.adapt(paper,old,'postprocess',replay_legacy=True)
            current=N.adapt(paper,new,'postprocess')
            self.assertEqual(json.loads(legacy.read_text())[0]['title'],'de Souza A-K, Choi DB, et al')
            self.assertEqual(json.loads(current.read_text())[0]['title'],'Which waves? A comparison')
            self.assertNotEqual(current.read_bytes(),legacy.read_bytes())
            self.assertIn('native-first-6',N.V.MODERN)
            self.assertNotEqual(N.V.POLICY,'native-first-6')
