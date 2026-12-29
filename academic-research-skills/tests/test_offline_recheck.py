"""Positive online evidence may replace missing evidence, never a contrary finding."""
import copy, json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/research-paper-workflow/scripts'))
import delivery46 as D

class Recheck(unittest.TestCase):
    def setUp(self):
        spec={'offline':True,'verification':'4.6','claim_policy':'all','source_scope':'check_excerpts'}
        self.first={'started_ns':4,'id':'x','v4':{'publication':spec}}
        self.last=copy.deepcopy(self.first)
        self.last.update(started_ns=9,id='y')
        self.last['v4']['publication']['offline']=False
        c=dict(status='unverified',line=8,text='Published outcome',evidence=[1],comparison={'a':2})
        self.old=dict(paper={'sha256':'hash'},rows=[dict(id=1,raw='Reference',metadata={'doi':'id'},
            proof=[],claims=[c],identity='unverified')])
        self.new=copy.deepcopy(self.old)
        self.new['rows'][0]['identity']='verified'
        self.new['rows'][0]['claims'][0]['status']='supported'
    def covered(self):
        return D.covered_offline(self.first,self.old,self.last,self.new)
    def test_exact(self):
        self.assertTrue(self.covered())
    def test_evidence_only(self):
        for key,value in [('identity','conflict'),('identity','verified'),('raw','other'),
            ('candidate_flags',['doi']),('metadata',{'doi':'other'}),('proof',[42]),
            ('live_metadata',{'status':'retraction_signal'}),('edition_check',{'status':'withdrawn'})]:
            with self.subTest(key=key,value=value),patch.dict(self.old['rows'][0],{key:value}):
                self.assertFalse(self.covered())
        for key,value in [('status','unsupported'),('status','misattributed'),('status','partial'),
                          ('line',9),('text','different'),('evidence',[2]),('comparison',{})]:
            with self.subTest(key=key,value=value),patch.dict(self.old['rows'][0]['claims'][0],{key:value}):
                self.assertFalse(self.covered())
    def test_excerpts_with_empty_assessment(self):
        old=self.old['rows'][0]['claims'][0]
        new=self.new['rows'][0]['claims'][0]
        old.update(comparison=D.Q.template(),support_anchor='')
        new.update(support_anchor='verified-anchor')
        self.assertTrue(self.covered())
        for k,v in [('support_anchor','different'),('derived_percentages',[1]),('evidence',[3]),
                    ('comparison',{}),('comparison',dict(D.Q.template(),extra='unexpected'))]:
            with self.subTest(k=k),patch.dict(old,{k:v}):
                self.assertFalse(self.covered())
        for axis in D.Q.AXES:
            with patch.dict(old['comparison'][axis],relation='conflicts'):
                self.assertFalse(self.covered())
        with patch.dict(old,evidence=[]),patch.dict(old['comparison']['scope'],reason='existing observation'):
            self.assertFalse(self.covered())

    def test_scope(self):
        for target,key,value in [(self.new,'rows',[]),(self.new,'appendix',[1]),(self.last,'started_ns',2),
            (self.last,'started_ns',4),(self.last,'id','x'),(self.new['paper'],'sha256','mismatch'),
            (self.new['rows'][0],'claims',[]),(self.new['rows'][0],'identity','unverified'),
            (self.first['v4']['publication'],'offline',False),(self.last['v4']['publication'],'offline',True),
            (self.last['v4']['publication'],'source_scope','other'),(self.last['v4']['publication'],'verification','old')]:
            with self.subTest(key=key,value=value),patch.dict(target,{key:value}):
                self.assertFalse(self.covered())
    def test_preserve_and_reconcile(self):
        with tempfile.TemporaryDirectory() as t:
            paths=[]
            for name,start,book in [('a',self.first,self.old),('b',self.last,self.new)]:
                h=Path(t)/name
                h.mkdir()
                for fn,data in [('begin',start),('references',book),('finish',{'step_id':start['id']})]:
                    (h/(fn+'.json')).write_text(json.dumps(data))
                paths.append(h/'references.json')
            def audit(path,*_):
                r=D.bind(Path(path).with_name('finish.json'))
                if Path(path)==paths[0]:raise D.OfflineEvidenceGap(self.first,self.old,r)
                return dict(ledger=D.bind(path),receipt=r,identity='one',legacy=False,verified46=True,count=1,claims=1)
            with patch.object(D,'audit_ledger',side_effect=audit):
                for order in [paths,paths[::-1]]:
                    a=D.select(order,self.old['paper'],set())
                    self.assertTrue(a['clear'])
                    self.assertEqual((len(a['excluded']),len(a['superseded']),len(a['disputed'])),(1,1,0))
                self.assertFalse(D.select(paths[:1],self.old['paper'],set())['clear'])
                self.old['rows'][0]['identity']='conflict'
                self.assertTrue(D.select(paths,self.old['paper'],set())['conflict'])
