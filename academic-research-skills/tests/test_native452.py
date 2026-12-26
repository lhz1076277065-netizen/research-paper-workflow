import unittest,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/common/scripts'))
import native_dispatch as N,native_review as R
class Resolution(unittest.TestCase):
    def test_cid_fonts(self):
        warn='[WARN] PDF 中以下字体可能未嵌入: /ABC+Font.'
        raw='name type encoding emb sub uni object ID\n-----\nABC+Font CID TrueType Identity-H yes yes yes 12 0'
        self.assertTrue(R.font_match(warn,raw))
        self.assertFalse(R.font_match(warn+'\n[WARN] another',raw))
        self.assertFalse(R.font_match(warn,raw.replace('yes yes','no yes')))
        self.assertFalse(R.font_match(warn+' /other',raw))
    def test_source_and_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'draft.md'
            p.write_text('Ethics approval concerns only the source trial.')
            src=p.with_name('source.txt');src.write_text('The original trial was approved by committee A.')
            side=p.with_name(p.name+'.review.json')
            data=dict(sha256=N.ref(p)['sha256'],declarations=[dict(line=1,text=p.read_text(),scope='This covers only the original trial.',status='limited',sources=[dict(file=N.F.ref(src),quote=src.read_text())])])
            side.write_text(json.dumps(data))
            self.assertIn('[claim:C001]',R.annotate(p,Path(tmp),'lint_manuscript'))
            self.assertNotIn('[claim:',p.read_text())
            self.assertFalse((Path(tmp)/'manifest.json').exists())
            src.write_text('changed')
            with self.assertRaises(ValueError):R.annotate(p,Path(tmp),'lint_manuscript')
            p.write_text('changed')
            with self.assertRaises(ValueError):R.annotate(p,Path(tmp),'lint_manuscript')
    def test_abstract_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'draft.md'
            p.write_text('Abstract\nHere\nIntroduction\nThere\nReferences\nFirst')
            self.assertIn('# Abstract',R.annotate(p,Path(tmp),'check_acronyms'))
            self.assertEqual(R.flags(Path(tmp),'check_acronyms'),['--scopes','body,abstract_en'])
    def test_truncated_list_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'text.bib'
            j=dict(findings=[dict(field='author',message='作者名格式不一致',level='ErrorLevel.WARNING',location='entry:ref8')])
            p.write_text('@misc{ref8,\nauthor = {Doe, A. and Li, B. and others},\n}')
            self.assertTrue(R.only_others(j,p))
            p.write_text('@misc{ref8,\nauthor = {Doe, A. and B. Li and others},\n}')
            self.assertFalse(R.only_others(j,p))
    def test_review_not_permission(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'draft.md';p.write_text('A text for review.')
            s=p.with_name(p.name+'.review.json')
            s.write_text(json.dumps(dict(sha256=N.ref(p)['sha256'],local_review={'scope':'submission','completed':True})))
            with self.assertRaises(ValueError):R.annotate(p,Path(tmp),'lint_manuscript')
    def test_footer_review(self):
        import zipfile
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'blind.docx'
            with zipfile.ZipFile(p,'w') as z:
                z.writestr('word/footer1.xml','<w:ftr xmlns:w="test"><w:t>Name omitted</w:t></w:ftr>')
            self.assertEqual(R.identity_surfaces(p),[['word/footer1.xml','check nonempty running text']])
    def test_figure_report_levels(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            (d/'stderr.log').touch()
            for level,want in [('PASS','executed'),('WARN','findings'),('FAIL','findings')]:
                (d/'stdout.log').write_text(json.dumps(dict(summary=dict(ready=True,counts={'PASS':1,'WARN':0,'FAIL':0}),findings=[dict(level=level)])))
                self.assertEqual(N.evaluate('validate_figure',0,d),want)
            self.assertEqual(N.evaluate('validate_figure',1,d),'findings')
