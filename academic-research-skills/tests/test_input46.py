"""Public fixtures. No project material, paths, author identities or network calls."""
import csv
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/common/scripts'))
import native_dispatch as N
import native46 as V

class Input46(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d=Path(t.name).resolve()
        self.table=self.d/'data.csv'
        self.table.write_text('key,value\n1,1\n2,3\n3,5\n4,9\n')
        self.role='data-preparation'

    def dispatch(self,label,files=None,role=None,reuse=None):
        files=files or [self.table]
        role=role or self.role
        ref=N.dispatch(role,files,self.d/label,reuse=reuse)
        return ref,N.verify(ref,role,files)

    def test_station_header_mapping_and_precise_tool_view(self):
        headers=['# File Updated: 2024-03-09\n','# Data version 4.1.2\n','# Site: Valley, Site 3\n']
        raw=self.table.read_bytes()
        self.table.write_bytes(''.join(headers).encode()+raw)
        before=N.ref(self.table)
        _,data=self.dispatch('one')
        self.assertEqual(len(data['calls']),4)
        item=data['materials'][0]['table']
        self.assertEqual(item['headers'],headers)
        self.assertEqual((item['records'],item['header_line']),(4,4))
        for c in data['calls']:
            job=N.C.load(c['record']['path'])
            self.assertEqual(job['input'],before)
            self.assertEqual(Path(job['prepared']['path']).read_bytes(),raw)
        self.assertEqual(N.ref(self.table),before)

    def test_contamination_does_not_run_malformed_table_or_block_other_files(self):
        bad=self.d/'bad.csv'
        bad.write_text('name,val\na,1\nb,2\nEOF; wf check job,missing\n')
        paths=[bad,self.table]
        r=N.dispatch(self.role,paths,self.d/'bad')
        body=N.C.load(r['path'])
        self.assertEqual(body['status'],'failed')
        self.assertEqual(body['errors'][0]['action'],'quarantine')
        self.assertEqual(body['new_processes'],4)
        self.assertEqual(N.C.load(self.d/'bad/quarantine.json')[0]['sha256'],N.ref(bad)['sha256'])
        self.assertTrue(all(N.C.load(c['record']['path'])['input']==N.ref(self.table) for c in body['calls']))
        with self.assertRaisesRegex(ValueError,'第 4 行'):
            N.verify(r,self.role,paths)
        self.assertIn('EOF;',bad.read_text())

    def test_unknown_header_tail_and_huge_measurement_fail_closed(self):
        for raw in ('# notes\nkey,x\na,2\n','key,x\na,2\nb\n','key,x\na,1e180\n',
                    'key,x\na,-Infinity\n','key,x\na,1.01e400\n','x,x\n1,2\n'):
            self.table.write_text(raw)
            with self.subTest(header=raw[:14]), self.assertRaisesRegex(ValueError,'预检'):
                N.plan(self.role,[self.table])

    def test_long_calendar_and_identifier(self):
        rows=[('0007','0'*60+'101'*101),('0008','0'*60+'110'*101)]
        self.table.write_text('id,calendar\n'+''.join(x+','+y+'\n' for x,y in rows))
        _,data=self.dispatch('one')
        self.assertEqual(data['materials'][0]['table']['column_types'],{'id':'identifier','calendar':'calendar'})
        for c in data['calls']:
            job=N.C.load(c['record']['path'])
            self.assertEqual(job['exit'],0)
            with Path(job['prepared']['path']).open() as stream:
                encoded=list(csv.reader(stream))[1:]
            self.assertEqual(encoded,[['text:'+x,'text:'+y] for x,y in rows])

    def test_explicit_field_contract_bound_to_raw_data(self):
        self.table.write_text('category,value\n'+'2'*300+',2\n')
        with self.assertRaisesRegex(ValueError,'category'):
            N.plan(self.role,[self.table])
        side=self.d/'data.csv.native.json'
        desc={'sha256':N.ref(self.table)['sha256'],'role':'table','columns':{'category':'identifier'}}
        side.write_text(json.dumps(desc))
        r,body=self.dispatch('one')
        self.assertEqual(body['materials'][0]['table']['column_types']['category'],'identifier')
        desc['columns']['category']='numeric'
        side.write_text(json.dumps(desc))
        with self.assertRaisesRegex(ValueError,'用途'):
            N.verify(r,self.role,[self.table])
        self.table.write_text('category,value\n7,2\n')
        with self.assertRaisesRegex(ValueError,'SHA-256'):
            N.plan(self.role,[self.table])

    def test_source_not_a_manuscript(self):
        folder=self.d/'refs'/'journal';folder.mkdir(parents=True)
        source=folder/'a.txt';source.write_text('Third-party citation text. '*10)
        author=self.d/'Cover_letter.txt';author.write_text('[AUTHOR NAME]')
        role='paper-deep-reading'
        _,body=self.dispatch('one',[source],role)
        self.assertEqual(body['status'],'not_applicable')
        self.assertTrue(body['materials'][0]['source_review_required'])
        jobs=N.plan(role,[source,author])
        self.assertIn('lint_manuscript',[x['tool'] for x in jobs])
        self.assertEqual({x['path'] for x in jobs},{str(author)})
        # Older archival receipts must reproduce the historical routing.
        self.assertTrue(any(x['tool']=='lint_manuscript' for x in N._plan(role,[source])))
        side=self.d/'Cover_letter.txt.native.json'
        side.write_text(json.dumps({'sha256':N.ref(author)['sha256'],'role':'source'}))
        with self.assertRaisesRegex(ValueError,'跳过核查'):
            N.plan(role,[author])

    def test_explicit_source_and_scope_change(self):
        src=self.d/'third-party.txt';src.write_text('Previously published sample text. '*8)
        side=src.with_name(src.name+'.native.json')
        self.assertTrue(N.plan('paper-audit',[src]))
        side.write_text(json.dumps({'role':'source','sha256':N.ref(src)['sha256']}))
        r,_=self.dispatch('one',[src],'paper-audit')
        side.unlink()
        with self.assertRaisesRegex(ValueError,'用途'):
            N.verify(r,'paper-audit',[src])

    def test_relocation_retains_evidence_not_a_new_process(self):
        r,old=self.dispatch('base')
        moved=self.table.rename(self.d/'moved.csv')
        with patch.object(N,'run_one',side_effect=AssertionError('spurious new call')):
            rr,bound=self.dispatch('moved',[moved],reuse=r)
        self.assertEqual(bound['calls'],old['calls'])
        self.assertEqual(bound['new_processes'],0)
        self.assertEqual(bound['origin'],r)
        with self.assertRaisesRegex(ValueError,'输入'):
            N.verify(r,self.role,[moved])
        log=Path(old['calls'][0]['record']['path']).parent/'stdout.log'
        log.write_text('stale data')
        with self.assertRaisesRegex(ValueError,'复用'):
            N.verify(rr,self.role,[moved])
        _,fresh=self.dispatch('repaired',[moved],reuse=r)
        self.assertEqual(fresh['new_processes'],4)

    def test_changed_number_sidecar_runtime_or_role_reruns(self):
        orig=self.table.read_bytes()
        r,_=self.dispatch('base')
        self.table.write_bytes(orig.replace(b'4,9',b'4,7'))
        _,a=self.dispatch('changed',reuse=r)
        self.assertEqual(a['new_processes'],4)
        self.table.write_bytes(orig)
        _,a=self.dispatch('newrole',role='data-discovery',reuse=r)
        self.assertEqual(a['new_processes'],4)
        with patch.object(V,'runtime',return_value={'environment':'changed'}):
            _,a=self.dispatch('runtime',reuse=r)
            self.assertEqual(a['new_processes'],4)
        (self.d/'data.csv.native.json').write_text(json.dumps(
            {'role':'table','columns':{'key':'text'},'sha256':N.ref(self.table)['sha256']}))
        _,a=self.dispatch('side',reuse=r)
        self.assertEqual(a['new_processes'],4)

    def test_no_reuse_when_checks_are_path_or_document_sensitive(self):
        doc=self.d/'paper.md'
        doc.write_text('Sample for document check. '*10)
        r,_=self.dispatch('docs',[doc],'manuscript-review')
        _,items=self.dispatch('docs2',[doc],'manuscript-review',r)
        self.assertEqual(items['new_processes'],len(items['calls']))
        self.assertNotIn('origin',items)

    def test_failed_child_not_erased_by_sibling_success(self):
        original=N.run_one
        def flaky(job,*a,**kw):
            if job['tool']=='tabular_profile':raise OSError('simulated child launch error')
            return original(job,*a,**kw)
        with patch.object(N,'run_one',side_effect=flaky):
            ref=N.dispatch(self.role,[self.table],self.d/'one')
        dat=N.C.load(ref['path'])
        self.assertEqual(dat['status'],'failed')
        self.assertEqual(dat['new_processes'],3)
        with self.assertRaisesRegex(ValueError,'child launch error'):
            N.verify(ref,self.role,[self.table])

    def test_profile_reuses_validated_view(self):
        tool=N.resolve('tabular_profile',N.CACHE)[1]
        job={'tool':N.F.ref(tool),'input':N.F.ref(self.table)}
        start=dict(id='test',capability=self.role,inputs=[job['input']],
                   v4=dict(dir=str(self.d/'begin'),cache=str(N.CACHE),native=[job]))
        N.attach(start)
        with patch.object(N,'run_one',side_effect=AssertionError('duplicate execution')):
            profiles=N.profile_records(start)
        self.assertEqual(profiles[0]['job'],job)
        self.assertEqual(profiles[0]['exit'],0)
        Path(profiles[0]['result']['path']).write_text('{}')
        with self.assertRaises(ValueError):
            N.profile_records(start)

    def test_completion_counts_reused_checks_separately(self):
        start=dict(capability=self.role,id='one',inputs=[N.F.ref(self.table)],
                   v4=dict(dir=str(self.d/'step'),cache=str(N.CACHE)))
        N.attach(start)
        summary=N.complete(start,[self.table],True)
        self.assertEqual((summary['new_processes'],summary['reused_checks'],summary['count']),(4,4,8))
        self.assertEqual(N.complete(start,[self.table],False,summary),summary)

    def test_blind_table_contract_and_stale_record(self):
        root=self.d/'panel'
        data=root/'editor/input/data'
        data.mkdir(parents=True)
        p=data/'signals.csv'
        p.write_text('label,value\n'+'2'*300+',3\n')
        private=root/'.local-evidence/data'
        private.mkdir(parents=True)
        side=private/'signals.csv.native.json'
        side.write_text(json.dumps({'sha256':N.ref(p)['sha256'],'role':'table','columns':{'label':'text'}}))
        r=N.panel_boundary(root)
        self.assertEqual(N.panel_boundary(root,r),r)
        self.assertFalse((data/side.name).exists())
        side.write_text(json.dumps({'sha256':'different'}))
        with self.assertRaisesRegex(ValueError,'字段声明'):
            N.panel_boundary(root,r)

    def test_bridge_must_be_identical_for_another_installation(self):
        # Exercise a real worker path without changing an installed file.
        self.table.write_text('value,other\n1,4\n2,11\n3,8\n4,12\n5,19\n')
        other=self.d/'worker-copy'/'native_worker.py'
        other.parent.mkdir()
        shutil.copyfile(N.WORKER,other)
        r,_=self.dispatch('analysis',[self.table],'analysis-execution')
        with patch.object(N,'WORKER',other):
            self.assertTrue(N.verify(r,'analysis-execution',[self.table])['calls'])
            other.write_text('changed')
            with self.assertRaisesRegex(ValueError,'桥接'):
                N.verify(r,'analysis-execution',[self.table])
