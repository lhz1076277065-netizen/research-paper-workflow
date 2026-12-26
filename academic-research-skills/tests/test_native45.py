import json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/common/scripts'))
import native_dispatch as N, workflow as W, professional_flow as F
class Native(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.text=self.root/'paper.md'
        self.text.write_text('This report compares repeated observations.\n'*5)
    def test_no_command_no_receipt(self):
        note=self.root/'plan.json'
        note.write_text('{}')
        with self.assertRaisesRegex(ValueError,'没有适用'):
            W.main(W.parse(['native-run','--input',str(note),'--destination',str(self.root/'probe')]))
    def test_no_public_query_without_flag(self):
        p=self.root/'public-query.json'
        p.write_text(json.dumps(dict(doi='10.1111/example',title='Public example')))
        with self.assertRaisesRegex(ValueError,'network'):
            N.dispatch('paper-audit',[p],self.root/'public')
    def test_pinned_cli_tamper(self):
        paths=[self.text]
        r=N.dispatch('manuscript-review',paths,self.root/'run')
        data=N.verify(r,'manuscript-review',paths)
        self.assertIn('check_acronyms',[c['tool'] for c in data['calls']])
        report=Path(data['calls'][0]['record']['path'])
        self.assertGreater(json.loads(report.read_text())['pid'],0)
        (report.parent/'stdout.log').write_text('fabricated')
        with self.assertRaisesRegex(ValueError,'执行文件'):N.verify(r,'manuscript-review',paths)
    def test_input_and_omission(self):
        r=N.dispatch('paper-deep-reading',[self.text],self.root/'run')
        file=Path(r['path'])
        data=json.loads(file.read_text())
        data['calls'].pop()
        file.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,'计划缺失'):N.verify(F.ref(file),'paper-deep-reading',[self.text])
        self.text.write_text('new')
        with self.assertRaisesRegex(ValueError,'输入'):N.verify(F.ref(file),'paper-deep-reading',[self.text])
    def test_workflow_begin(self):
        def call(*args):return W.main(W.parse(['--root',str(self.root),*args]))
        call('init','--goal','read observations','--steps','paper-deep-reading')
        r=call('begin','paper-deep-reading','--task',str(self.text),'--input',str(self.text))
        self.assertEqual(r['upstream']['status'],'executed')
        self.assertTrue(r['upstream']['calls'])
    def test_guide_declaration_rejected(self):
        import contextlib,io
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            rc=N.C.main(['use','--mode','native_in_host','--functions-run','--id','kdense-writing','--prepared','x','--input','x','--output','x','--step','read','--out',str(self.root/'forged.json')])
        self.assertEqual(rc,2)
        self.assertFalse((self.root/'forged.json').exists())
    def test_real_output_mandatory(self):
        p=self.root/'table.csv'
        p.write_text('x,y\n1,2\n2,4\n3,7\n')
        d=self.root/'step'
        b=dict(capability='data-preparation',id='abc',inputs=[F.ref(p)],v4=dict(dir=str(d),cache=str(N.CACHE)))
        N.attach(b)
        r=N.complete(b,[p],True)
        self.assertGreaterEqual(r['count'],6)
        with self.assertRaises(ValueError):N.complete(b,[p],False,None)
        report=json.loads(Path(r['output']['path']).read_text())
        Path(report['calls'][0]['record']['path']).write_text('{}')
        with self.assertRaises(ValueError):N.complete(b,[p],False,r)
    def test_bibtex_separators(self):
        self.assertEqual(N.bib_authors('Wu, M., Liu, C.-C., and Liu, K.-P.'),'Wu, M. and Liu, C.-C. and Liu, K.-P.')
        self.assertEqual(N.bib_authors('Lu, H., & Doe, J.'),'Lu, H. and Doe, J.')
    def test_cell_not_value_elsewhere(self):
        t=self.root/'data.csv';t.write_text('id,count\n17,44\n44,55\n')
        p=self.root/'evidence-claims.json'
        for idx,value in enumerate(['44','17']):
            p.write_text(json.dumps([dict(source=t.name,row=1,column='count',value=value)]))
            r=N.dispatch('paper-audit',[p],self.root/str(idx))
            self.assertEqual(N.verify(r,'paper-audit',[p])['calls'][0]['status'],['executed','findings'][idx])
