"""Synthetic fixtures only. No dispatch, downloaded sources, or external actions."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/common/scripts'))
import autonomy as A
import continuity47 as C
import independent as I
import panel
import phase_control as P
import research47 as G
import workflow as W


class Evidence(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base=Path(t.name).resolve()
        self.root=self.base/'project'
        self.s=A.init(self.root,'Synthetic research')
        self.data=self.root/'data'
        self.data.mkdir()

    def test_read_only_continuation_binds_prior_snapshot_and_budget(self):
        src=self.root/'snapshot'
        src.mkdir()
        (src/'paper.txt').write_text('Initial manuscript')
        self.s.update(version='4.6.2',input=panel.manifest(src),review_rounds_used=2)
        P.save(self.root/'autonomy.json',self.s)
        (self.root/'PAUSE').touch()
        files=panel.manifest(self.root)
        with patch.object(I,'child',side_effect=AssertionError('unexpected dispatch')):
            report=W.main(W.parse(['continuity','--root',str(self.root)]))
            self.assertEqual(report['followups_left'],0)
            self.assertTrue(report['paused'])
            self.assertFalse(report['dispatch'])
            self.assertEqual(A.run(self.root,once=True)['status'],'resume_required')
            self.assertEqual(panel.manifest(self.root),files)
            (src/'paper.txt').write_text('Replacement')
            with self.assertRaises(ValueError):W.main(W.parse(['resume','--root',str(self.root),'--once']))
            self.assertTrue((self.root/'PAUSE').exists())
            self.assertEqual(P.load(self.root/'autonomy.json'),self.s)

    def test_scoped_answers(self):
        source=self.root/'answers.txt'
        source.write_text('Question one, answer A\nQuestion two, answer B')
        answers=[]
        for i,key in enumerate(['rights','funding']):
            path=self.root/(key+'.txt')
            path.write_text('applicability '+key)
            answers.append(dict(key=key,kind=key,source=source.name,sha256=I.sha(source),
                                quote=source.read_text().splitlines()[i],depends_on={path.name:I.sha(path)}))
        record=dict(project=C.identity(self.root),answers=answers)
        self.assertEqual(C.confirmations(self.root,record),C.confirmations(self.root,record))
        self.assertNotIn('answer A',(self.root/'.rpw-author.json').read_text())
        self.assertEqual((self.root/'.rpw-author.json').stat().st_mode & 0o777,0o600)
        other=self.base/'other'
        A.init(other,'An unrelated task')
        with self.assertRaises(ValueError):C.confirmations(other,record)
        with self.assertRaises(ValueError):C.confirmations(self.root,dict(record,answers=[dict(answers[0],quote='missing')]))
        (self.root/'rights.txt').write_text('different')
        state=C.preview(self.root)['confirmations']
        self.assertEqual(state['rights']['state'],'recheck')
        self.assertEqual(state['funding']['state'],'on_file')
        self.assertFalse(state['funding']['authority'])

    def pilot(self,cmd='python3 pilot.py'):
        trial=self.data/'observed.txt'
        trial.write_text('difference = 0\n')
        (self.data/'pilot.py').write_text("print('difference = 0')")
        log=self.root/'events.log'
        log.write_text(json.dumps(dict(item=dict(type='command_execution',command=cmd,exit_code=0))))
        receipt=dict(log=str(log),log_sha=I.sha(log))
        plan=dict(claim='An observable difference',unit='group',independence='Between groups only',
                  baseline='Reference',falsifier='No stable difference')
        url='https://example.org/nearest'
        x=dict(plan=plan,kind='quantitative',profile='quantitative-observational',nearest=url,
               delta='Narrow novel contrast',rival='Assignment bias',decision='Retain null result',
               coverage=['Group membership','Measure variation','Interval bounds','No causal inference'],
               script='pilot.py',observed='difference = 0')
        row=dict(id='one',question='First question',test='contrast',value='decision',novelty='specific gap',
                 counterevidence='alternative',sources=[url],venue='example',limits='sample',scores=[4]*6,
                 pilot=trial.name,screen=x)
        other=dict(row,id='two',question='Second question',scores=[5]*6,pilot='',
                   screen=dict(x,attempts=['Missing data release','Missing comparison group']))
        P.save(self.data/'candidates.json',[row,other])
        return A.shortlist(self.data),receipt

    def test_screen_preserves_failed_high_priority_and_null(self):
        rows,receipt=self.pilot()
        with patch.object(A.frontier,'start',return_value=receipt):
            self.data.rename(self.root/'frontier')
            A.step(self.root,self.s)
        self.assertEqual(self.s['stage'],'experiment')
        self.assertEqual(self.s['screening']['excluded'],['two'])
        self.assertEqual(P.load(self.root/'ranking.json')[0]['id'],'two')
        choice=self.s['candidates'][0]
        checked=G.frozen(self.root,self.s,choice)
        self.assertEqual(checked['observed'],'difference = 0')
        with self.assertRaises(ValueError):
            G.validate_choice(choice,dict(candidate='other',kind='quantitative',science=checked['plan']))
        (self.root/'frontier/observed.txt').write_text('difference = 1')
        with patch.object(A,'worker',side_effect=AssertionError('ran before proof')):
            with self.assertRaises(ValueError):A.step(self.root,self.s)

    def test_block_fake_pilot_or_missing_design(self):
        for cmd in ('echo python3 pilot.py','python3 pilot.py || true','cat pilot.py','python3 -c "print(1)" pilot.py'):
            rows,receipt=self.pilot(cmd)
            with self.assertRaises(ValueError):G.screen(self.data,rows,receipt)
        rows,receipt=self.pilot()
        rows[-1]['screen']['coverage']=[]
        with self.assertRaises(ValueError):G.screen(self.data,rows,receipt)
        rows,receipt=self.pilot()
        rows[0]['screen']['attempts']=['Same approach']*2
        with self.assertRaises(ValueError):G.screen(self.data,rows,receipt)

    def test_quoted_claims_files_and_positions(self):
        text=['A synthetic comparison','Abstract shows 12 units','Body reports 12 units','Other value 112 units']
        def cite(q):return dict(file='paper.docx',quote=q)
        with zipfile.ZipFile(self.data/'paper.docx','w') as z:
            z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'+
                       ''.join('<w:p><w:r><w:t>'+t+'</w:t></w:r></w:p>' for t in text)+'</w:document>')
        P.save(self.data/'venue.json',{})
        (self.data/'output.txt').write_text('estimate = 12')
        (self.data/'appendix.txt').write_text('appendix 12 units')
        spec=dict(kind='quantitative',files=panel.manifest(self.data),
                  sections=dict(zip(['title','abstract','body'],map(cite,text))),
                  claims=[dict(id='mean',value='12',source=dict(file='output.txt',quote='estimate = 12'),
                               mentions=[cite(text[1]),cite(text[2]),dict(file='appendix.txt',quote='appendix 12 units')])])
        self.assertEqual(len(G.compare(self.data,spec)['checks']['mean']),4)
        bad=copy.deepcopy(spec)
        bad['claims'][0]['mentions'].append(cite(text[3]))
        with self.assertRaisesRegex(ValueError,'mean'):G.compare(self.data,bad)
        (self.data/'appendix.txt').write_text('appendix 11 units')
        with self.assertRaises(ValueError):G.compare(self.data,spec)
        spec['files']=panel.manifest(self.data)
        with self.assertRaisesRegex(ValueError,'appendix'):G.compare(self.data,spec)


if __name__=='__main__':
    unittest.main()
