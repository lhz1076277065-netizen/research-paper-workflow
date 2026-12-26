import subprocess,sys,tempfile,unittest,os
from pathlib import Path
root=Path(__file__).resolve().parents[1]
class Install(unittest.TestCase):
    def test_clean(self):
        with tempfile.TemporaryDirectory(prefix='research test ') as d:
            home=Path(d)
            dest=home/'.agents/skills'
            def run(*args,ok=True):
                r=subprocess.run([sys.executable,'-B',str(root/'install.py'),*args],cwd=d,env=dict(os.environ,HOME=d),capture_output=True,text=True)
                self.assertEqual(r.returncode==0,ok,r.stderr)
                return r.stdout
            self.assertIn('updated 19',run())
            self.assertEqual(len(list(dest.glob('*/SKILL.md'))),19)
            self.assertIn('updated 0',run('--check'))
            self.assertIn('updated 0',run())
            other=dest/'untouched';other.mkdir()
            p=dest/'research-paper-workflow/SKILL.md'
            p.write_text('changed')
            run(ok=False);run('--check',ok=False)
            self.assertEqual(p.read_text(),'changed')
            self.assertIn('updated 1',run('--replace'))
            self.assertTrue(other.exists())
            self.assertEqual(next(dest.parent.glob('rpw-stage-*/previous/*/SKILL.md')).read_text(),'changed')
            run('--check')
            run('--dest',str(home/'extra'))
            project=home/'project';project.mkdir()
            for task in [['init','--full','--goal','Compare two synthetic data tables'],['status']]:
                subprocess.run([sys.executable,'-B',str(p.parent/'scripts/workflow.py'),*task],cwd=project,env=dict(os.environ,HOME=d),check=True,stdout=subprocess.DEVNULL)
if __name__=='__main__':unittest.main()
