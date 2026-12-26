import tempfile,unittest,sys,json,zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/common/scripts'))
import native_dispatch as N,native_review as R
class Checks(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.d=Path(t.name).resolve()
 def test_titles(self):
  with zipfile.ZipFile(self.d/'paper.docx','w') as z:
   z.writestr('docProps/core.xml','<core xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>A study</dc:title></core>')
  with patch.object(R.A,'extract',return_value='Different title'):
   with self.assertRaisesRegex(ValueError,'word'):R.title_check(self.d)
  (self.d/'paper.pdf').touch()
  with patch.object(R.A,'extract',return_value='A study'),patch('subprocess.run') as proc:
   proc.return_value.returncode=0
   proc.return_value.stdout=b'Title: old title'
   with self.assertRaisesRegex(ValueError,'pdf'):R.title_check(self.d)
   proc.return_value.stdout=b'Title: A study'
   self.assertEqual(R.title_check(self.d)['pdf'],'A study')
 def test_running_text(self):
  d=self.d
  with zipfile.ZipFile(d/'paper.docx','w') as z:z.writestr('word/header1.xml','<w:h xmlns:w="t"><w:t>Review copy</w:t></w:h>')
  R.running_digests(d/'paper.docx',d)
  (d/'identity-surfaces.json').write_text(json.dumps(R.identity_surfaces(d/'paper.docx')))
  self.assertTrue(R.pending_identity(d))
  for name in ['Review copy','Other']:
   (d/'review.json').write_text(json.dumps(dict(local_review=dict(completed=True,policy_checked=True),running_text={'word/header1.xml':name})))
   self.assertEqual(bool(R.pending_identity(d)),name!='Review copy')
 def test_warnings(self):
  (self.d/'stdout.log').write_text('FONTS [FAIL]\nMETADATA [MANUAL]')
  (self.d/'stderr.log').write_text('FutureWarning: legacy dependency')
  self.assertEqual(R.triage('validate_format',self.d,'findings'),['metadata_manual','format_error','runtime_warning'])
