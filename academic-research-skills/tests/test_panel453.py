from pathlib import Path
import sys,tempfile,unittest,zipfile,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/common/scripts'))
import native_dispatch as N
class PanelIsolation(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()
        self.src=self.root/'editor/input';self.src.mkdir(parents=True)
        (self.src/'sources').mkdir()
        (self.src/'sources/x.pdf').write_text('unrelated publisher document')
        self.doc=self.src/'paper.docx'
        with zipfile.ZipFile(self.doc,'w') as z:
            z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:r><w:t>Sample text</w:t></w:r></w:p></w:document>')
        (self.src/'paper.txt').write_text('Sample text')
    def test_distinct_materials(self):
        self.assertEqual(N.review_materials(self.src),[self.doc])
        (self.src/'paper.txt').write_text('Sample text extra')
        with self.assertRaisesRegex(ValueError,'不一致'):N.review_materials(self.src)
    def test_private_review_isolated_and_bound(self):
        folder=self.root/'.local-evidence';folder.mkdir()
        side=folder/'paper.docx.review.json'
        side.write_text(json.dumps(dict(sha256=N.ref(self.doc)['sha256'])))
        record=N.panel_boundary(self.root)
        self.assertEqual(N.panel_boundary(self.root,record),record)
        self.assertFalse((self.src/side.name).exists())
        side.write_text(json.dumps(dict(sha256='modified')))
        with self.assertRaisesRegex(ValueError,'不是本次'):N.panel_boundary(self.root,record)
    def test_manifest_after_anonymization(self):
        (self.src/'support').mkdir()
        p=self.src/'support/attachment.zip'
        for data in [b'author',b'blind']:
            import hashlib
            with zipfile.ZipFile(p,'w') as z:
                z.writestr('README.txt',data)
                z.writestr('SHA256SUMS.txt',hashlib.sha256(b'author').hexdigest()+'  README.txt\n')
            if data==b'author':self.assertEqual(N.check_supplements(self.src)[p.name]['checked'],1)
            else:
                with self.assertRaisesRegex(ValueError,'哈希不符'):N.check_supplements(self.src)
    def test_rendered_panel_shift(self):
        a=dict(schema_version=1,backend='python-matplotlib',figure=dict(width_pt=500,height_pt=300),panels=[
            dict(id=str(i),bbox_pt=[20+220*i,30,210+220*i,220],grid_id='g',row_start=0,row_stop=1,col_start=i,col_stop=i+1) for i in range(2)],exemptions=[])
        p=self.root/'panel-layout.json'
        for n in range(2):
            p.write_text(json.dumps(a))
            r=N.dispatch('scientific-visualization',[p],self.root/f'check{n}')
            self.assertEqual(N.verify(r,'scientific-visualization',[p])['calls'][0]['status'],['executed','findings'][n])
            a['panels'][1]['bbox_pt'][1]+=10
    def test_stale_supplement_title(self):
        from unittest.mock import patch
        s=self.src/'support';s.mkdir()
        doc=s/'Supporting_Information.docx';doc.write_text('fixture')
        with patch.object(N.A,'extract',side_effect=lambda p:p.read_text() if p==doc else 'A new title describing the updated research topic'):
            doc.write_text('Supporting information\nAn older title about the results of a different comparison')
            with self.assertRaisesRegex(ValueError,'题名'):N.check_titles(self.src)
            doc.write_text('Supporting information\nA new title describing the updated research topic')
            self.assertIn('support/Supporting_Information.docx',N.check_titles(self.src))
