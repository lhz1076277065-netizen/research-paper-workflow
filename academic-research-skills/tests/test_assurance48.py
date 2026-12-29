"""Generated, fictitious materials only."""
from pathlib import Path
import io,json,sys,tempfile,unittest,zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/common/scripts'))
import assurance48 as A, repository48 as R, native_dispatch as N, professional_flow as F, workflow as W

def packed(items,mode=0):
    f=io.BytesIO()
    with zipfile.ZipFile(f,'w',mode) as z:
        for k,v in items.items():z.writestr(k,v)
    return f.getvalue()

class Assurance(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.p=Path(t.name).resolve()
        self.doc=self.p/'study.docx'
        self.raw={'word/document.xml':b'<w/>','word/media/graph.png':b'img'}
        self.doc.write_bytes(packed(self.raw))
        self.h=F.ref(self.doc)['sha256']
        self.archive=self.p/'output.zip'
        self.archive.write_bytes(packed({'article.docx':self.doc.read_bytes(),'curve.eps':b'vector'}))
    def test_inventory(self):
        r=A.inventory(self.archive,self.h)
        self.assertEqual(set(r['images']),{'article.docx!word/media/graph.png','curve.eps'})
        with self.assertRaises(ValueError):A.inventory(self.archive,'wrong')
    def test_unsafe_members(self):
        for name in ['../escape','/absolute','C:/local','a/../b','a\\b','ARTICLE.docx']:
            self.archive.write_bytes(packed({'article.docx':self.doc.read_bytes(),name:b'v'}))
            with self.assertRaises(ValueError):A.inventory(self.archive,self.h)
    def test_container(self):
        b=self.p/'copy.docx';b.write_bytes(packed(self.raw,zipfile.ZIP_DEFLATED))
        self.assertTrue(A.same_payload(self.doc,b))
        for name in ('word/document.xml','word/media/graph.png','word/header.xml','docProps/core.xml'):
            b.write_bytes(packed({**self.raw,name:b'different'}))
            self.assertFalse(A.same_payload(self.doc,b))
    def test_figure_routing(self):
        def tools(p):
            return {x['tool'] for x in N.plan('scientific-visualization',[p])}
        for n in ('curve.eps','chart.svg','FigS3.pdf','Main panel.pdf','custom.pdf'):
            p=self.p/n;p.write_bytes(b'test')
            self.assertIn(p,N.materials(self.p))
            self.assertIn('check_figure',tools(p))
        p=self.p/'config.pdf';p.write_bytes(b'test')
        self.assertEqual(tools(p),{'validate_format'})
        self.assertIn('check_figure',[q['tool'] for q in N._plan('scientific-visualization',[p],modern=False)])
        for role in ('figure','preview','portrait'):
            side=p.with_name(p.name+'.native.json')
            side.write_text(json.dumps(dict(role=role,sha256=F.ref(p)['sha256'])))
            self.assertEqual('check_figure' in tools(p),role=='figure')
        p.write_bytes(b'new')
        with self.assertRaises(ValueError):tools(p)
    def test_step_scope(self):
        d=self.p/'.research-v4'/'step';dest=d/'upstream-input';dest.mkdir(parents=True)
        p=d.parent/'phase.json';f=dest/'native.json'
        f.write_text('{}');r=F.ref(f);role='research-intake'
        (d.parent/'project.json').write_text(json.dumps(dict(phase='.research-v4/phase.json',id='u')))
        p.write_text(json.dumps(dict(id='u',v4=dict(tasks=[dict(id=role,dir=str(d))]))))
        a=dict(id='step',phase=dict(path=str(p),id='u'),capability=role,v4=dict(native_first=r,cache='pinned'),inputs=[F.ref(self.doc)])
        (d/'begin.json').write_text(json.dumps(a))
        self.assertEqual(A.registered(self.p,dest,role,[self.doc]),('step','pinned'))
        with self.assertRaises(ValueError):A.registered(self.p,dest,role,[self.archive])
        f.write_text('{"step":"step"}')
        with self.assertRaises(ValueError):A.registered(self.p,dest,role,[self.doc])
    def test_gate(self):
        raw=packed({'word/document.xml':b'<x/>'});h=A.sha(raw)
        self.archive.write_bytes(packed({'main.docx':raw}))
        spec=dict(files=[],archive=self.archive,receipts={'final-expression':str(self.doc)},images={})
        def valid(*a):return dict(outputs=[{'sha256':h}])
        self.assertEqual(A.archive_gate(spec,h,valid)['figure_checks'],[])
        with self.assertRaises(ValueError):A.archive_gate(spec,h,lambda *a:dict(outputs=[]))
        self.archive.write_bytes(packed({'main.docx':raw,'F.svg':b's'}))
        with self.assertRaises(ValueError):A.archive_gate(spec,h,valid)
        f=self.p/'F.svg';f.write_bytes(b's');spec['files']=[{'path':str(f)}]
        with self.assertRaises(ValueError):A.archive_gate(spec,h,valid)
    def test_unfinished_and_foreign(self):
        p=self.p/'main.json';st=dict(id='main',status='active',v4={'tasks':[dict(id='research-intake',depends_on=[])]})
        p.write_text(json.dumps(st));q=self.p/'foreign.json';q.write_text(json.dumps(dict(st,id='foreign')))
        r=R.audit(dict(paper=self.doc,project_id='main',phases=[str(p),str(q)]))
        self.assertFalse(r['covered']);self.assertEqual(len(r['phase_errors']),1)
        self.assertEqual(r['stages']['research-intake'],'no-receipt')
    def test_version_bound(self):
        b=dict(inputs=[F.ref(self.doc)],outputs=[F.ref(self.archive)])
        self.assertFalse(R.bound('manuscript-writing',b,self.h))
        self.assertTrue(R.bound('manuscript-review',b,self.h))
        self.assertFalse(R.bound('submission-packaging',b,self.h))
