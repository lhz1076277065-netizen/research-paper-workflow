"""Fixtures contain only invented role identifiers and test strings."""
import sys, tempfile, json, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/common/scripts'))
import review_link as R

class Links(unittest.TestCase):
    def test_split(self):
        self.assertEqual(R.decisions('科学判决 | PASS\n资格判决 | BLOCKED'),('PASS','BLOCKED'))
        self.assertEqual(R.decisions('science = PASS\nsubmission = HOLD'),('PASS','HOLD'))
        for s in ('PASS', 'science PASS', 'science PASS science FAIL submission PASS'):
            with self.assertRaises(ValueError): R.decisions(s)

    def test_ref(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'report.md'
            p.write_text('original')
            h=R.F.ref(p)['sha256']
            self.assertEqual(R.ref(p,h)['sha256'],h)
            p.write_text('replacement')
            with self.assertRaises(ValueError): R.ref(p,h)

    def test_source(self):
        with self.assertRaises(ValueError):
            R.check({'project_id':'wrong'}, {'project_id':'other'})

    def test_trace(self):
        with tempfile.TemporaryDirectory() as d:
            log=Path(d)/'session.jsonl'
            trace=[dict(type='session_meta',payload=dict(id='a',source=dict(subagent=dict(thread_spawn=dict(parent_thread_id='main',agent_path='/root/e'))))),
                dict(type='response_item',payload=dict(type='function_call_output',output='old-word new-word')),
                dict(type='event_msg',payload=dict(type='task_complete'))]
            log.write_text(''.join(json.dumps(r)+'\n' for r in trace))
            def run(forks, changed=False):
                return R.observe(dict(log=log,agent='a'),'main',{'/root/e':forks},'old-word','new-word','zip-file',changed)
            self.assertEqual(run([('x','none')]),('/root/e','x'))
            for forks in ([],[('x','all')],[('x','none'),('z','none')]):
                with self.assertRaises(ValueError): run(forks)
            with self.assertRaises(ValueError): run([('x','none')],True)
            with log.open('a') as f:
                f.write(json.dumps(dict(type='event_msg',payload=dict(type='turn_aborted')))+'\n')
            with self.assertRaises(ValueError): run([('x','none')])

    def test_original_lines(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'report.md'
            f.write_text('HOLD\ncheck the population')
            h=R.F.ref(f)['sha256']
            issue=dict(id='e1',report_sha=h,line=2,issue='check the population',role='editor',status='open')
            original=dict(issues=[issue],rounds=[dict(index=1,seats=dict(editor=dict(report_sha=h,report=str(f))))])
            link=dict(seats=dict(editor=dict(report='new',agent='b',followup=None)))
            out=R.historical_index(original,link)
            self.assertFalse(out['closes_original_issues'])
            self.assertEqual(out['items']['e1']['original_status'],'open')
            issue['line']=1
            with self.assertRaises(ValueError): R.historical_index(original,link)
