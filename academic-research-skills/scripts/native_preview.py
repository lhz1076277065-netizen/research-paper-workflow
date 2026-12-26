"""Run the unchanged SciPilot CLI against the supported PyMuPDF import."""
import runpy,sys
from pathlib import Path
if __name__=='__main__':
    import pymupdf
    sys.modules['fitz']=pymupdf
    script=Path(sys.argv[1]).resolve()
    if script.name!='visual_qa.py':raise ValueError('expected visual_qa.py')
    sys.argv=sys.argv[1:]
    sys.path.insert(0,str(script.parent))
    runpy.run_path(str(script),run_name='__main__')
