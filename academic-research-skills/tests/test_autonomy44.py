import hashlib,json,os,sys,tempfile,unittest,uuid,time
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src/common/scripts'))
import autonomy as A,independent as I,panel,repair,source_audit as S,workflow as W,phase_control as P,recovery44

class Autonomous(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base=Path(t.name).resolve()
        self.root=self.base/'job'
        self.src=self.base/'input'
        self.src.mkdir()
        (self.src/'paper.txt').write_text('Body for an isolated test.')
        P.save(self.src/'venue.json',dict(journal='Fixture',type='Research',date='2026-12-21',rules='test sample',peers=['a','b'],url='https://example.org'))
    def fake(self,folder,prompt,*args,**kw):
        tid=uuid.uuid4().hex
        rec=folder.parent/('.receipts-'+folder.name)
        rec.mkdir(exist_ok=True)
        out=rec/'answer.md'
        out.write_text('REVISE\n[重大] First sentence | observed discrepancy | remove claim | verify original\n'+'test '*28)
        log=rec/'events.jsonl'
        (rec/'request.txt').write_text(prompt)
        log.write_text(json.dumps(dict(type='thread.started',thread_id=tid))+'\n')
        r=dict(thread=tid,prompt=hashlib.sha256(prompt.encode()).hexdigest(),report=str(out),digest=I.sha(out),log=str(log),log_sha=I.sha(log))
        P.save(rec/'completed.json',r)
        return r
    def test_zero_topic_and_budget(self):
        s=A.init(self.root,None,minutes=6)
        self.assertEqual(s['stage'],'frontier')
        self.assertEqual(s['deadline'],A.init(self.root,None,minutes=100)['deadline'])
        (self.root/'PAUSE').touch()
        self.assertEqual(A.run(self.root)['pause_reason'],'user_pause')
        self.assertEqual(A.next_actions(self.root,s),[])
    def test_existing_no_extra_project(self):
        s=A.init(self.root,'review',src=self.src)
        self.assertEqual(s['stage'],'review')
        self.assertEqual(s['scope'],'existing_manuscript')
        with self.assertRaises(ValueError):A.init(self.root,'other')
    def test_duplicate_review_rejected(self):
        with patch.object(I,'child',side_effect=self.fake):
            r=panel.review(self.src,self.root)
            self.assertFalse(r['clear'])
            self.assertEqual(len(panel.issues(self.root,self.src)),6)
            x=self.root/'.receipts-critic/completed.json'
            receipt=P.load(x)
            receipt['thread']=r['seats']['field']['thread']
            P.save(x,receipt)
            with self.assertRaises(ValueError):panel.validate(self.root,panel.SEATS)
    def test_no_leakage(self):
        (self.src/'support').mkdir()
        (self.src/'support/拒稿.txt').write_text('previous')
        with self.assertRaises(ValueError):panel.freeze(self.src,self.root)
    def test_changed_paper(self):
        with patch.object(I,'child',side_effect=self.fake):
            panel.review(self.src,self.root)
        (self.src/'paper.txt').write_text('changed')
        with self.assertRaises(ValueError):panel.sealed(self.root,self.src)
    def test_missing_seat(self):
        def run(folder,*args):
            if folder.name=='editor':raise ValueError('fixture')
            return self.fake(folder,*args)
        with patch.object(I,'child',side_effect=run):
            with self.assertRaises(ValueError):panel.review(self.src,self.root)
        self.assertFalse((self.root/'frozen.json').exists())
        self.assertEqual(list(P.load(self.root/'missing.json')),['editor'])
    def test_revise_not_dead_end(self):
        (self.root/'citation').mkdir(parents=True)
        P.save(self.root/'citation/finish.json',dict(publication=dict(clear=False,blocked=[3,4],gaps=['doi'])))
        state=P.init('focused','test')
        state['v4']=W.graph(['citation-audit'])
        state['v4']['tasks'][0]['dir']=str(self.root/'citation')
        with patch.object(W,'assess',return_value={'citation-audit':'needs_revision'}):
            s=W.status(self.root/'phase.json',state)
        self.assertEqual(s['next'],['repair:citation-audit'])
        self.assertEqual(len(s['repairs']),3)
    def test_pilot_comparison(self):
        c=dict(value='value',novelty='gap',counterevidence='challenge',test='test',sources=['https://example.org/article'],venue='Journal',limits='n',scores=[3]*6)
        P.save(self.src/'candidates.json',[dict(c,id='one',question='x'),dict(c,id='two',question='y',scores=[4]*6)])
        self.assertEqual(A.shortlist(self.src)[0]['id'],'two')
        P.save(self.src/'candidates.json',[dict(c,id='one',question='x'),dict(c,id='two',question='x')])
        with self.assertRaises(ValueError):A.shortlist(self.src)
    def test_orphan_author_and_appendices(self):
        t="Testing (Li, 2022; O'Donncha et al., 2021).\nReferences\nLi, Y. (2022). Waves. Test.\nAppendices\nDOI: 10.1234/DATA."
        self.assertEqual(S.coverage(t)['missing'][0]['key'],"O'Donncha 2021")
        self.assertEqual(S.coverage(t)['appendix_dois'],['10.1234/data'])
        self.assertNotIn('Appendices',S.records(t)[1][0]['raw'])
    def test_quoted_and_numeric(self):
        t='Lee et al. (2023) and [2–3].\nReferences\nLee, S. and L. Yu. 2023. “A study.” Science 7.\nFigure legends\nFigure 1'
        rows=S.records(t)[1]
        self.assertEqual(rows[0]['year'],'2023')
        self.assertEqual(rows[0]['title'],'A study')
        self.assertTrue(S.coverage(t)['missing'])
    def test_repair_unique_identity_only(self):
        t='Clark (2023).\nReferences\nClark, S. (2023). Testing. Example Journal. https://doi.org/10.1111/wrong'
        c=dict(authors=['S Clark'],year=2023,title='Testing',publication='Example Journal',doi='10.1111/right')
        self.assertIn('10.1111/right',repair.correct_dois(t,{'1':[c]})[0])
        self.assertEqual(repair.correct_dois(t,{'1':[c,dict(c,doi='10.1111/another')]})[0],t)
    def test_wakeup_scope(self):
        a,b=recovery44.config(self.root)
        self.assertEqual(a.parent,self.root)
        self.assertIn('tick',b['ProgramArguments'])
        self.assertNotIn('API_KEY',str(b))
    def test_agent_stage_horizon_reassess_and_user_pause(self):
        state=P.init('focused','test',autonomous_plan=True)
        state['deadline']=time.time()-1
        state['v4']=W.graph(['citation-audit'])
        with patch.object(W.repair,'tasks',return_value=[dict(role='citation-audit')]):
            self.assertEqual(W.status(self.root/'phase.json',state)['next'],['repairs'])
            state['status']='paused'
            self.assertEqual(W.status(self.root/'phase.json',state)['next'],[])
    def test_unchanged_complete_cli_recovered(self):
        root=self.base/'worker'
        folder=self.base/'.receipts-worker'/'old'
        folder.mkdir(parents=True)
        (folder/'answer.md').write_text('actual fixture output')
        (folder/'request.txt').write_text('frozen')
        (folder/'events.jsonl').write_text('{"type":"thread.started","thread_id":"fixture"}\n{"type":"turn.completed"}\n')
        result=I.child(root,'frozen')
        self.assertTrue(result['recovered'])
        self.assertEqual(result['thread'],'fixture')
    def test_revision_records_open_and_repair_evidence(self):
        state=A.init(self.root,'review',src=self.src)
        with patch.object(I,'child',side_effect=self.fake):
            A.step(self.root,state)
        self.assertEqual(state['stage'],'revision')
        d=self.root/'revision1'
        d.mkdir()
        (self.src/'paper.docx').write_text('technical sample only')
        A.ensurecopy(self.src,d/'snapshot')
        state['release_hold']=dict(reason='policy')
        P.save(d/'changes.json',[dict(id=x['id'],status='open',reason='requires more evidence',evidence=['snapshot/paper.txt','snapshot/paper.docx']) for x in state['unresolved']])
        with patch.object(A,'worker',return_value=d):A.step(self.root,state)
        self.assertEqual(state['status'],'needs_evidence')
        self.assertEqual(len(state['unresolved']),6)
    def test_returned_reports_must_match_frozen_paper(self):
        with patch.object(I,'child',side_effect=self.fake):
            panel.review(self.src,self.root)
        (self.root/'editor.md').write_text('replaced')
        with self.assertRaises(ValueError):panel.sealed(self.root,self.src)
    def test_frozen_followup_cannot_change(self):
        with patch.object(I,'child',side_effect=self.fake):
            panel.review(self.src,self.root,target={'editor':['original']})
            with self.assertRaisesRegex(ValueError,'复审问题'):
                panel.review(self.src,self.root,target={'editor':['different']})
            self.assertEqual(P.load(self.root/'editor/followup.json'),['original'])
            P.save(self.root/'editor/followup.json',['different'])
            with self.assertRaises(ValueError):panel.sealed(self.root,self.src,['editor'])
    def test_empty_target_never_starts_full_panel(self):
        with patch.object(I,'child',side_effect=self.fake) as child:
            with self.assertRaises(ValueError):panel.review(self.src,self.root,target={})
            child.assert_not_called()
