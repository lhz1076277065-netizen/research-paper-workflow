from pathlib import Path
import json,tempfile,unittest,sys,subprocess,datetime
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/research-paper-workflow/scripts'))
import workflow as W, citation46 as Q, control46 as X, delivery46 as D,publication_check as Pub

class Control(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup);self.p=Path(t.name).resolve()
    def fn(self,k,obj):
        f=self.p/k; f.write_text(json.dumps(obj));return f
    def call(self,*args):return W.main(W.parse([str(a) for a in args]))
    def test_interior(self):
        for x in [{'results':[{'children':[{'exit':2}]}]},{'child':{'exit':2}},{'story':{'x':{'verdict':'revise'}}},
                  {'guard':{'allowed':False}},{'review':{'problems':['unread']}},{'publication':{'clear':False}},
                  {'phase_status':'paused'},{'steps':{'x':'needs_revision'}},{'exit_code':1},{'findings':['lint']}]:
            self.assertNotEqual(X._result(x),'recorded',x)
        self.assertEqual(X._result({'status':'completed','exit':0}),'recorded')
    def test_supervise_or_role_map_not_cleared(self):
        for x in [{'review':{'conditions':[{'mandatory':True}],'round_clear':True}},
                  {'review':{'round_clear':False,'problems':[]}},
                  {'professional':{'phase':'paused'}},{'professional':{'steps':[{'execution_verified':False}]}},
                  {'steps':[{'status':'stale: moved'}]},{'children':{'editor':{'returncode':2}}}]:
            self.assertNotEqual(X._result(x),'recorded',x)
        self.assertEqual(X._result({'review':{'round_clear':True,'conditions':[]}}),'recorded')
    def test_cli_nonzero(self):
        spec=self.fn('job.json',dict(root=str(self.p),jobs=[dict(args=['check']),dict(args=['status'])]))
        cp=subprocess.run([sys.executable,W.__file__,'sequence','--manifest',str(spec),'--destination',str(self.p/'b')],capture_output=True)
        self.assertEqual(cp.returncode,2)
        self.assertEqual(len(json.loads(cp.stdout)['attempts']),1)
        self.assertEqual(json.loads(cp.stdout)['attempts'][0]['exit'],2)
    def test_cli_inner_false_success(self):
        spec=self.fn('job.json',dict(root=str(self.p),jobs=[dict(args=['check'])]))
        fake=self.p/'fake.py';fake.write_text('print(\'{"result":{"children":[{"returncode":2}]}}\')')
        a=X.run_sequence(spec,self.p/'b',fake)
        self.assertEqual(a['status'],'blocked')
        self.assertEqual(a['attempts'][0]['exit'],0)
    def test_nesting(self):
        p=self.p/'primary';p.mkdir()
        self.call('init','--goal','design','--root',p,'--steps','research-design')
        q=p/'child';q.mkdir();m=p/W.META/'phase.json';prior=m.read_bytes()
        x=self.call('init','--resume-existing','--root',q,'--steps','citation-audit')
        self.assertFalse(x['created']);self.assertEqual(x['missing_steps'],['citation-audit'])
        self.assertFalse((q/W.META).exists())
        other=self.p/'independent';other.mkdir()
        res=self.call('init','--goal','audit','--parent-project',p,'--root',other,'--steps','citation-audit')
        self.assertEqual(res['project_link']['id'],x['project_id'])
        self.assertEqual(m.read_bytes(),prior)
    def test_cancelled(self):
        s=dict(id='x',status='active',professional_pending=[dict(step_id='gone',status='cancelled')],v4=dict(tasks=[dict(id='a')]))
        r=X.state_summary(s)
        self.assertEqual(r['history_cancelled'],1)
        self.assertEqual(r['missing'],['a'])
        self.assertFalse(r['handoff_files_complete'])
    def test_handoff(self):
        events=[dict(id='a',owner='x',status='assigned'),dict(id='a',owner='x',status='interrupted')]
        self.assertFalse(X.tasks(events)['complete'])
        end=dict(id='a',owner='y',status='completed',artifacts=[W.F.ref(self.fn('out',{'a':1}))])
        end['receipt']=W.F.ref(self.fn('proof',end))
        with self.assertRaises(ValueError):X.tasks(events+[end])
        items=events+[dict(id='a',owner='y',status='taken_over',reason='interrupted',**{'from':'x'}),end]
        self.assertTrue(X.tasks(items)['complete'])
        with self.assertRaises(ValueError):X.tasks(items+[end])
        with self.assertRaises(ValueError):X.tasks(events[1:])
        interrupted=[dict(e,owner='y') for e in events]
        with self.assertRaises(ValueError):X.tasks(interrupted+[end])
        self.assertTrue(X.tasks(interrupted+[dict(id='a',owner='y',status='running',reason='resumed'),end])['complete'])
        (self.p/'out').write_text('changed')
        with self.assertRaises(ValueError):X.tasks(items)
    def test_metadata(self):
        ref=dict(title='Reports',doi='10.1001/test')
        def get(url):
            v={'DOI':ref['doi'],'title':['Reports'],'relation':{'has-part':[]}}
            return dict(http='200'),dict(message=v)
        with patch.object(Q.A,'get',side_effect=get):
            self.assertEqual(Q.metadata_status(ref)['status'],'matched_metadata_only')
        with patch.object(Q.A,'get',return_value=({'http':'200'},{'message':{'DOI':ref['doi'],'updated-by':[{'type':'correction'}]}})):
            self.assertEqual(Q.metadata_status(ref)['status'],'review_changes')
        with patch.object(Q.A,'get',return_value=({'http':'200'},{'message':{'DOI':ref['doi'],'updated-by':[{'type':'retraction'}]}})):
            self.assertEqual(Q.metadata_status(ref)['status'],'retraction_signal')
    def test_venue(self):
        terms=['Research','open invitations','deadline 2038-06-01','no fees','AI disclosure','data must be provided','author eligibility']
        rules=[dict(quote=x,at=Q.A.now(),official=True) for x in terms]
        z={k:dict(rule=i,status='verified',basis='This condition matches '+k,excerpt=terms[i]) for i,k in enumerate(Q.VENUE)}
        v=dict(section='Research',deadline='2038-06-01T00:00:00Z',route='special',rules=rules,policy_checks=z)
        z['deadline']['value']=v['deadline']
        self.assertEqual(Q.venue_gaps(v),[])
        v['deadline']=z['deadline']['value']='2038-07-01T00:00:00Z'
        self.assertIn('deadline:not_in_rule',Q.venue_gaps(v))
        z['fees']=z['section']
        self.assertIn('fees:topic',Q.venue_gaps(v))
    def test_changed_claim(self):
        c=dict(line=2,text='Cohort participants had a disagreement rate of 5% per trial.',status='supported')
        r=dict(id=1,raw='Test Paper',claims=[c]);e=dict(quote=c['text'],file={'sha256':'1'},locator='p1',kind='fulltext')
        c['evidence']=[e]
        c['comparison']={k:dict(relation='matches',claim=q,source=q,reason='checked specific '+k) for k,q in zip(Q.AXES,['participants','disagreement','rate','per trial','Cohort'])}
        c['support_anchor']=Q.anchor(r,c)
        self.assertFalse(Q.semantic_gaps(r,c))
        c['text']='Cohort participants had an accuracy gain of 5% per trial.'
        self.assertIn('possible_endpoint_or_direction_conflict',Q.semantic_gaps(r,c))
        self.assertIn('unbound_claim_or_quote',Q.semantic_gaps(r,c))
        e['quote']='There was a disagreement rate of 25% per trial.'
        self.assertIn('percentage_without_source',Q.warnings(c))
        e['quote']=c['text']='There was no significant improvement.'
        self.assertEqual(Q.warnings(c),[])
        e['kind']='abstract'
        self.assertIn('no_fulltext',Q.semantic_gaps(r,c))
    def test_selection(self):
        h={'sha256':'abc'}
        one,two=[self.fn(k,dict(paper=h)) for k in ['one','two']]
        def result(p,identity):return dict(ledger=dict(path=str(p)),legacy=(p==two),verified46=(p==one),identity=identity)
        with patch.object(D,'audit_ledger',side_effect=[result(one,'a'),result(two,'b')]):
            self.assertTrue(D.select([one,two],h,set())['conflict'])
        with patch.object(D,'audit_ledger',side_effect=[result(one,'a'),result(two,'a')]):
            self.assertTrue(D.select([one,two],h,set())['clear'])
    def test_stale_receipt(self):
        phase=self.fn('phase.json',dict(id='a',status='completed',v4=dict(tasks=[dict(id='test',dir=str(self.p/'new'))])))
        start=dict(phase={'path':str(phase),'id':'a'},capability='test')
        with self.assertRaisesRegex(ValueError,'当前任务'):D.current_receipt(self.p/'old/finish.json',start,{'a'})
    def test_version_is_not_correction(self):
        dataset=dict(doi='10.1234/foo',titles=[dict(title='Data')],relatedIdentifiers=[dict(relationType='IsVersionOf',relatedIdentifier='10.1234/x')])
        with patch.object(Q.A,'get',side_effect=lambda u:({'http':'200'},dict(data=dict(attributes=dataset))) if 'datacite' in u else ({'http':'404'},{})):
            out=Q.metadata_status(dataset)
        self.assertEqual(out['status'],'matched_metadata_only')
        self.assertEqual(out['matches'][0]['relations']['IsVersionOf'],'10.1234/x')
    def test_auto_draft_and_revision_repaired(self):
        import autonomy as U,zipfile
        def make(directory,wrong,surface):
            folder=self.p/directory;(folder/'snapshot').mkdir(parents=True)
            safe='Our evidence is limited to this local test.'
            bad='The approach universally improves recall.'
            with zipfile.ZipFile(folder/'snapshot/paper.docx','w') as z:
                z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:t>'+(bad if wrong and surface=='paper.docx' else safe)+'</w:t></w:p></w:document>')
            for name in ['paper.txt','cover_letter.txt','captions.md']:
                (folder/'snapshot'/name).write_text(bad if wrong and name==surface else safe)
            (folder/'changes.json').write_text('[]')
            return folder
        state=dict(branches=[dict(science=dict(limitations=['reversal']))])
        for i,surface in enumerate(['paper.docx','paper.txt','cover_letter.txt','captions.md']):
            name='revision'+str(i) if i else 'author';n=i or None
            one=make(name,True,surface);two=make(name+'-bounded',False,surface)
            self.assertTrue(U.screen_scope(state,one),surface)
            with patch.object(U,'worker',return_value=two):
                self.assertEqual(U.bounded_snapshot(self.p,state,one,n),two)
                if i:self.assertEqual(U.revision_folder(self.p,state,n),two)
            self.assertTrue(U.screen_scope(state,one))
            self.assertFalse(U.screen_scope(state,two))
    def test_stale_anchor_and_unreviewed_correction(self):
        row=dict(metadata=dict(doi='10.1234/example'),edition_check=dict(status='checked',source_id='10.1234/example',reason='checked on the official record',record=dict(official=True,at=Q.A.now(),url='https://example.org/10.1234/example',quote='metadata')))
        self.assertFalse(Q.source_status(row,lambda e:True))
        row['live_metadata']=dict(status='review_changes',attempts=[dict(at=Q.A.now())])
        self.assertFalse(Q.source_status(row,lambda e:True))
        row['edition_check'].update(status='correction_accounted_for',impact='Different section',correction=dict(at=Q.A.now()))
        self.assertTrue(Q.source_status(row,lambda e:True))
        row['live_metadata']['status']='retraction_signal'
        self.assertFalse(Q.source_status(row,lambda e:True))

class DerivedPercent(unittest.TestCase):
    def test_derived_with_attached_operands(self):
        ev=[dict(file=dict(sha256='a'),kind='fulltext',locator='Table',quote=q) for q in ('Group A 12.5 5.0','Group B 4.0 2.0')]
        c=dict(line=1,text='Ratio increased 25.0%',evidence=ev)
        self.assertIn('percentage_without_source',Q.warnings(c))
        row={'raw':'Test','id':1};old=Q.anchor(row,c)
        proof=dict(display='25.0%',method='ratio_of_means_change',operands=[dict(evidence=k,value=v) for k,v in [(0,'12.5'),(0,'5.0'),(1,'4.0'),(1,'2.0')]])
        c['derived_percentages']=[proof]
        self.assertNotEqual(old,Q.anchor(row,c))
        self.assertEqual(Q.warnings(c),[])
        proof['operands'][0]['value']='2.5'
        self.assertTrue(Q.warnings(c))
        proof['operands'][0]['value']='12.5';proof['operands'][2]['evidence']=-1
        self.assertTrue(Q.warnings(c))
    def test_signed_precision_and_zero(self):
        ev=dict(kind='fulltext',quote='rates 3 4 0 and -25%')
        p=dict(display='-25.0%',method='relative_change',operands=[dict(evidence=0,value=v) for v in ('3','4')])
        c=dict(text='-25.0%',evidence=[ev],derived_percentages=[p])
        self.assertFalse(Q.warnings(c))
        p['operands'][1]['value']='0'
        self.assertTrue(Q.warnings(c))
        c['text']='25%'
        self.assertTrue(Q.warnings(c))

class VenueScope(unittest.TestCase):
    def test_special_to_regular_requires_review(self):
        a=dict(journal='J',type='A',section='Research',route='special',collection='Topic')
        b=dict(a,article_type='A')
        self.assertTrue(Q.same_target(a,b))
        for change in [dict(section='Ideas'),dict(route='regular',collection='none'),dict(collection='Topic B')]:
            self.assertFalse(Q.same_target(a,dict(b,**change)))
        self.assertFalse(Q.same_target(dict(journal='J',type='A'),b))
        self.assertTrue(Q.same_target(dict(journal='J',type='A'),b,False))

class CommandSchema(unittest.TestCase):
    def test_missing_optional_and_unknown_result(self):
        obj=dict(verified=['data-preparation'],phase_status='active')
        self.assertEqual(X.command_result('check',obj)['status'],'recorded')
        self.assertEqual(X.command_result('check',obj)['optional']['discovery'],'absent')
        self.assertEqual(X.command_result('check',dict(obj,discovery=None))['optional']['discovery'],'null')
        for z in [dict(foo=1),dict(obj,schema='9'),dict(obj,verified=[]),{'ok':True}]:
            self.assertEqual(X.command_result('check',z)['status'],'unknown')
        self.assertEqual(X.command_result('check',dict(obj,findings=['lint']))['status'],'findings')
        self.assertEqual(X.command_result('supervise',{'review':{'unassigned':['a']}})['status'],'unknown')
    def test_quality_exit_kept_distinct_from_crash(self):
        outcome={'kind':'quality_findings','exit':1}
        obj={'calls':[{'status':'findings','outcome':outcome}]}
        self.assertEqual(X._result(obj),'findings')
        outcome['exit']=137
        self.assertEqual(X._result(obj),'child_failed')
        outcome.update(kind='execution_failed',exit=1)
        self.assertEqual(X._result(obj),'child_failed')
