from pathlib import Path
import sys, unittest, tempfile, json
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/research-paper-workflow/scripts'))
import supervision as S, workflow as W,source_audit as A,independent as I,phase_control as P

class EvidenceRegression(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
    def cli(self,*args):
        return W.main(W.parse(['--root',str(self.root),*map(str,args)]))
    def test_temporary_archive_verified_after_move_and_tampering(self):
        self.cli('init','--steps','analysis-execution','--goal','test')
        p=self.root/'helper.py'
        p.write_text('source')
        folder=self.root/'saved'
        x=self.cli('archive','--destination',folder,'--dependency',p)
        self.assertEqual(x['status'],'bytes_verified_only')
        p.rename(self.root/'helper.bak')
        self.assertEqual(x,self.cli('check-archive','--destination',folder))
        next((folder/'objects').iterdir()).write_text('tampered')
        with self.assertRaises(ValueError):S.audit_bundle(folder)
    def test_nested_project_no_silent_reuse(self):
        self.cli('init','--steps','manuscript-writing','--goal','test')
        d=self.root/'revision';d.mkdir()
        with self.assertRaisesRegex(ValueError,'持久目录'):self.cli('init','--root',d,'--steps','manuscript-writing','--goal','test')
        self.assertFalse((d/'.research-v4').exists())
    def test_started_is_not_completed(self):
        d=self.root/'.receipts-field'/'trial'
        d.mkdir(parents=True)
        (d/'events.jsonl').write_text('{"type":"thread.started","thread_id":"A"}\n')
        self.assertEqual(S.trace_status(self.root,'field')['state'],'started_unconfirmed')
    def test_no_reusing_partial_or_failed_session(self):
        d=self.root/'.receipts-critic'/'trial';d.mkdir(parents=True)
        f=d/'events.jsonl'
        f.write_text('{"type":"thread.started","thread_id":"A"}\n{"type":"turn.failed"}\n')
        self.assertEqual(S.trace_status(self.root,'critic')['state'],'failed')
        r=d/'answer.md';r.write_text('Not a completed answer')
        P.save(d.parent/'completed.json',dict(thread='A',log=str(f),log_sha=I.sha(f),report=str(r),digest=I.sha(r)))
        with self.assertRaises(ValueError):S.trace_status(self.root,'critic')
    def test_docx_and_reader_text(self):
        import zipfile
        with zipfile.ZipFile(self.root/'paper.docx','w') as z:
            z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>n=52</w:t></w:r></w:p></w:body></w:document>')
        (self.root/'paper.txt').write_text('n=25')
        self.assertEqual(S.paired_text(self.root),'different')
        (self.root/'paper.txt').write_text('n=52')
        self.assertEqual(S.paired_text(self.root),'same')
    @patch('socket.getaddrinfo',return_value=[(2,1,6,'',('1.1.1.1',443))])
    def test_public_303_rechecks_redirect(self,dns):
        replies=[SimpleNamespace(stdout=x,returncode=0) for x in (b'\n303\nhttps://journal.example/rules',b'ok text '*100+b'\n200\n')]
        with patch.object(A.subprocess,'run',side_effect=replies):
            r=A.public_text('https://publisher.example',self.root)
            self.assertEqual(r['status'],'inspect_content')
            self.assertEqual([h['http'] for h in r['hops']],['303','200'])
            self.assertEqual(dns.call_count,2)
    def test_nonpublic_and_downgrade_both_refused(self):
        for to in ('https://local.example/','http://journal.example/rules'):
            with patch('socket.getaddrinfo',side_effect=[[(2,1,6,'',('1.1.1.1',443))],[(2,1,6,'',('127.0.0.1',443))]]),patch.object(A.subprocess,'run',return_value=SimpleNamespace(stdout=b'\n302\n'+to.encode(),returncode=0)) as curl:
                self.assertEqual(A.public_text('https://journal.example',self.root)['status'],'unavailable')
                self.assertEqual(curl.call_count,1)
    def test_bad_dependency(self):
        self.cli('init','--goal','test','--steps','analysis-execution')
        p=self.root/'source.txt';p.write_text('study source material')
        self.cli('begin','analysis-execution','--task',p,'--input',p)
        code=self.root/'code.py';verify=self.root/'verify.py';extra=self.root/'extra.py'
        code.write_text('import sys,pathlib;pathlib.Path(sys.argv[-1]).write_text("computed result");pathlib.Path(sys.argv[-1]+".png").write_bytes(b"fixture asset")')
        verify.write_text('import json,sys,hashlib,pathlib;print(json.dumps(dict(passed=True,outputs=[hashlib.sha256(pathlib.Path(sys.argv[-1]).read_bytes()).hexdigest()])))')
        extra.write_text('fixture')
        output=self.root/'result.txt';img=Path(str(output)+'.png')
        self.cli('run','analysis-execution','--script',code,'--verify',verify,'--output',output,'--dependency',extra,'--asset',img)
        self.assertTrue(S.inspect_steps(self.root)['steps'][0]['execution_verified'])
        extra.write_text('replacement')
        self.assertIn('error',S.inspect_steps(self.root)['steps'][0])

class CitationNames(unittest.TestCase):
    def test_wu_coauthors(self):
        ref=dict(authors='Wu, M., W. Zhang, Z. Zeng, C.-C. Liu, and K.-P. Liu.',title='Example',publication='People and Nature',year='2024',doi='10.1002/pan3.10540',claims=['x'])
        candidate=dict(ref,authors=['Meng Wu','Weizhe Zhang','Zhuo Zeng','Chi‐Chang Liu','Kuei‐Pin Liu'])
        self.assertEqual([],A.differences(ref,candidate))
        candidate['authors'][3:]=candidate['authors'][3:][::-1]
        self.assertEqual(['authors'],A.differences(ref,candidate))

class CacheIsolation(unittest.TestCase):
    def test_revision_cannot_move_prior_lookup(self):
        import publication_check as pub
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            old=root/'001.json'
            new=root/'new'
            spec=dict(cache=str(new),seed_cache=str(root))
            ref=dict(id=1,claims=['before'])
            raw=json.dumps(dict(ref=ref,attempts=[dict(at=A.now())],candidates=[]))
            old.write_text(raw)
            pub.seed_lookups(spec,[dict(ref,claims=['after'])])
            dest=new/old.name
            self.assertFalse(dest.exists())
            pub.seed_lookups(spec,[ref])
            self.assertEqual(raw,dest.read_text())
            dest.write_text('new')
            pub.seed_lookups(spec,[ref])
            self.assertEqual('new',dest.read_text())
            self.assertEqual(raw,old.read_text())

class DiscoveryInputs(unittest.TestCase):
    def test_skip_redirected_begin_but_keep_empirical_venue(self):
        import discovery as D
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'custom.json').write_text(json.dumps(dict.fromkeys('step skill role source revision story_guide boundary required'.split(),'x')))
            (root/'venue.json').write_text('{"measurements":[1,2,3]}')
            self.assertEqual(['venue.json'],[Path(r['path']).name for r in D.collect(root,None,set())])

class ChainTests(unittest.TestCase):
    def test_three_rounds(self):
        import panel,professional_flow as F,hashlib
        with tempfile.TemporaryDirectory() as tmp,patch.object(panel,'sealed',side_effect=lambda p,*args:P.load(p/'frozen.json')),patch.object(panel,'prompt',return_value='test'):
            root=Path(tmp).resolve()
            for n in range(3):
                d=root/str(n)
                d.mkdir()
                f=d/'frozen.json'
                a=d/'assignments.json'
                P.save(a,dict(field=['test']))
                s=dict(thread=str(n),started=n*2,ended=n*2+1,prompt=hashlib.sha256(b'test').hexdigest())
                P.save(f,dict(first_round=n==0,seats=dict(field=s),assignments_sha256=I.sha(a)))
                if n:
                    parent=root/str(n-1)
                    P.save(d/'review-lineage.json',dict(parent=str(parent),seal=F.ref(parent/'frozen.json'),source=F.ref(a)))
            self.assertEqual(panel.review_chain(d)['threads'],['0','1','2'])
            data=P.load(f)
            data['seats']['field']['thread']='0'
            P.save(f,data)
            with self.assertRaisesRegex(ValueError,'复用'):panel.review_chain(d)

class PendingReview(unittest.TestCase):
    def test_reconnecting_targeted_seat(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            e=d/'.receipts-editor'/'trial'
            e.mkdir(parents=True)
            P.save(d/'assignments.json',dict(editor=['one']))
            (e/'events.jsonl').write_text('{"type":"thread.started","thread_id":"A"}\n{"type":"error","message":"Reconnecting... 2/5"}\n')
            r=S.audit_panel(d)
            self.assertEqual(r['expected_seats'],1)
            self.assertEqual(r['completed'],0)
            self.assertEqual(r['roles']['editor']['state'],'reconnecting')
            self.assertFalse(r['roles']['editor']['inspection_required'])

class StatementSupport(unittest.TestCase):
    def test_same_source_different_claim(self):
        a=dict(status='supported',line=1,reason='same explanation',text='first result',evidence=[dict(quote='first passage'),dict(quote='second passage')])
        b=dict(a,line=2,text='second result',evidence=a['evidence'][::-1])
        rows=[dict(id=1,claims=[a,b])]
        self.assertEqual(W.Publication.repeated_support(rows),[[1,1,2]])
        b['reason']='only the second outcome is supported here'
        self.assertFalse(W.Publication.repeated_support(rows))

class ControlTests(unittest.TestCase):
    def test_probe_never_changes_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            v=d/'checker.py'
            t=d/'sample.csv'
            t.write_text('total,yield\n181,1\n')
            v.write_text("""import sys,csv,hashlib,json
from pathlib import Path
p=Path(sys.argv[-1])
assert next(csv.DictReader(p.open()))['total']=='181'
print(json.dumps(dict(passed=True,outputs=[hashlib.sha256(p.read_bytes()).hexdigest()])))
""")
            result=W.main(W.parse(['probe','--verify',str(v),'--output',str(t),'--mutate','1,1,total,999','--mutate','1,1,yield,0']))
            self.assertFalse(result['passed'])
            self.assertEqual([x['result'] for x in result['cases']],['rejected','accepted'])
            self.assertEqual(t.read_text(),'total,yield\n181,1\n')

class JournalStyle(unittest.TestCase):
    def test_inverted_and_question_title(self):
        r=dict(authors='Wu, M., Liu, C.-C., and Liu, K.-P.',title='Which change? Journal of Tests 5, 8',publication='https://doi.org/10.1000/example',year='2023',doi='10.1000/example',claims=['x'])
        m=dict(r,authors=['Meng Wu','Chi-Chang Liu','Kuei-Pin Liu'],title='Which change?',publication='Journal of Tests')
        self.assertEqual([],A.differences(r,m))
        self.assertIn('authors',A.differences(r,dict(m,authors=['Meng Wu','Kuei-Pin Liu','Chi-Chang Liu'])))
        self.assertIn('venue',A.differences(r,dict(m,publication='Other Review')))
        self.assertFalse(A.differences(dict(r,authors='Wu, M., Liu, C.-C., et al.'),m))
        self.assertIn('authors',A.differences(dict(r,authors='Wu, M., Liu, C.-C., Liu, K.-P., et al.'),m))

class PublicArticleAccess(unittest.TestCase):
    def test_scope_and_legacy_receipts(self):
        import panel,hashlib
        with patch.object(panel,'sources',return_value={'citation-audit':'source'}):
            text=panel.prompt('citations')
            self.assertIn(panel.PUBLIC_SCOPE,text)
            self.assertNotIn(panel.OLD_SCOPE,text)
            old=text.replace(panel.PUBLIC_SCOPE,panel.OLD_SCOPE)
            sha=lambda t:hashlib.sha256(t.encode()).hexdigest()
            self.assertTrue(panel.prompt_matches(sha(old),'citations'))
            self.assertTrue(panel.prompt_matches(sha(text),'citations'))
            self.assertFalse(panel.prompt_matches(sha(old+'extra'),'citations'))

class Excerpts(unittest.TestCase):
    def test_excerpt_collection_renamed(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'fulltext.txt'
            rows=[dict(id=4,claims=[dict(status='supported',evidence=[dict(file=dict(path=str(f)),kind='fulltext')])])]
            for body in ['Limited quotations only.',json.dumps([[4,'https://example.org','Table 3','fragment']])]:
                f.write_text(body)
                self.assertEqual(W.Publication.excerpt_conflicts(rows),[4])
            f.write_text('Official short release describing the measurement and its scope')
            self.assertEqual(W.Publication.excerpt_conflicts(rows),[])
