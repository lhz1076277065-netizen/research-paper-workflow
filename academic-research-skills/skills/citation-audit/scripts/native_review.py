"""Evidence-aware inputs for native checks. Never edit the author's file."""
import hashlib,json,re,subprocess
from pathlib import Path
import source_audit as A
import professional_flow as F

def require(condition,message):
    if not condition:raise ValueError(message)

def annotate(p,d,tool):
    text=A.extract(p)
    if tool=="lint_manuscript" and p.suffix.lower()==".docx":
        (d/"identity-surfaces.json").write_text(json.dumps(identity_surfaces(p)))
    lines=text.splitlines()
    side=p.with_name(p.name+'.review.json')
    review={}
    if side.exists():
        require(not side.is_symlink() and side.is_file(),'审阅说明必须为常规文件')
        review=json.loads(side.read_text())
        require(review['sha256']==F.ref(p)['sha256'],'审阅记录与原件不匹配')
        (d/'review.json').write_bytes(side.read_bytes())
    if tool=='check_acronyms':
        headings={'abstract','摘要','introduction','引言','references','参考文献','bibliography','figure legends','tables','appendix','keywords'}
        for i,line in enumerate(lines):
            if line.strip().lower() in headings or re.match(r'^Table 1[.] ',line):
                lines[i]='# '+line
        options=['--scopes',','.join(['body']+[scope for pattern,scope in [(r'abstract','abstract_en'),(r'摘要','abstract_zh')] if any(re.fullmatch(r'#*[ ]*'+pattern,s.strip(),re.I) for s in lines)])]
        for key,explanation in review.get('labels',{}).items():
            require(re.fullmatch('[A-Za-z0-9-]{2,18}',key) and key in text and len(explanation.strip())>=8,'缩写豁免必须说明原文中的具体代码或名称')
            options+=['--allow',key]
        (d/'scopes.json').write_text(json.dumps(options))
    elif tool=='lint_manuscript' and review:
        privacy=review.get('local_review')
        if privacy:
            require(privacy.get('scope')=='local_only' and all(len(str(privacy.get(k,'')).strip())>=12 for k in ['policy','checked','decision']),'缺本地处理边界和审查结果')
            (d/'manifest.json').write_text(json.dumps(dict(confidentiality_review=dict(completed=privacy.get('completed') is True,policy_checked=privacy.get('policy_checked') is True),submission_ready=False,scope='local_only')))
        seen=set()
        for j,item in enumerate(review.get('declarations',[]),1):
            i=item['line']-1
            require(0<=i<len(lines) and i not in seen and lines[i]==item['text'],'声明行与证据不匹配')
            seen.add(i)
            require(item.get('status') in ['limited','supported'] and len(item['scope'])>=20,'必须说明证据范围')
            require(item.get('sources'),'不能用标记代替证据')
            for source in item['sources']:
                f=Path(source['file']['path'])
                F.verify(source['file'])
                require(f.resolve()!=p.resolve() and f.suffix.lower() in ('.md','.txt','.csv','.json') and len(source['quote'])>=20 and source['quote'] in f.read_text(),'声明依据缺失或不可定位')
            lines[i]+=f' [claim:C{j:03}] [evidence:E{j:03}]'
    return '\n'.join(lines)+'\n'

def flags(d,tool):
    if tool=='lint_manuscript' and (d/'manifest.json').exists():return ['--manifest','manifest.json']
    if tool=='check_acronyms' and (d/'scopes.json').exists():return json.loads((d/'scopes.json').read_text())
    return []

def inspect_pdf(source,d):
    """Read Poppler's embedded-font column, including Type 0 descendant fonts."""
    try:
        p=subprocess.run(['pdffonts',str(source)],capture_output=True,timeout=30)
    except (OSError,subprocess.TimeoutExpired):return
    if p.returncode==0:(d/'pdffonts.txt').write_bytes(p.stdout)

def font_match(text,raw):
    rows=raw.splitlines()
    if len(rows)<3 or 'emb' not in rows[0]:return False
    names=set()
    for row in rows[2:]:
        fields=row.split()
        if len(fields)<7 or fields[-5]!='yes':return False
        names.add(fields[0])
    warnings=[line for line in text.splitlines() if '[WARN]' in line]
    if len(warnings)!=1 or '字体可能未嵌入' not in warnings[0] or 'FAIL' in text:return False
    listed={s.rstrip('.') for s in re.findall(r'/([A-Za-z0-9+_.-]+)',warnings[0])}
    return bool(listed) and listed<=names

def only_others(obj,path):
    """BibTeX 'and others' is a truncation marker, not a mismatched last name."""
    rows={}
    for block in path.read_text().split('@misc{')[1:]:
        key=block.split(',',1)[0]
        found=re.search(r'(?m)^author = [{]([^{}]+)[}],?$',block)
        if found:rows['entry:'+key]=found[1].split(' and ')
    for item in obj.get('findings',[]):
        if item.get('field')!='author' or item.get('message')!='作者名格式不一致' or item.get('level')!='ErrorLevel.WARNING':return False
        names=rows.get(item.get('location'),[])
        if len(names)<2 or names[-1]!='others' or not all(',' in x for x in names[:-1]):return False
    return bool(obj.get('findings'))

def identity_surfaces(p):
    """Report the surfaces, not the contact data. Headers may be absent from body text."""
    import zipfile,xml.etree.ElementTree as ET
    if p.suffix.lower()!='.docx':return []
    results=[]
    with zipfile.ZipFile(p) as z:
        for item in z.infolist():
            if not re.fullmatch(r'word/(?:header|footer|comments)\d*\.xml|docProps/core\.xml|word/_rels/.*\.rels',item.filename):continue
            require(item.file_size<=8000000,'Word 附加内容过大，请另行核对')
            root=ET.fromstring(z.read(item))
            if item.filename.endswith('.rels'):
                if any(e.get('Target','').lower().startswith('mailto:') for e in root):results.append([item.filename,'mail link'])
            elif item.filename=='docProps/core.xml':
                if any((e.text or '').strip() and e.tag.split('}')[-1] in ('creator','lastModifiedBy') for e in root):results.append([item.filename,'creator metadata'])
            elif any(re.search(r'[A-Za-z\u4e00-\u9fff@]',e.text or '') and (e.text or '').strip().lower() not in ('page','of') for e in root.iter() if e.tag.endswith('}t')):
                results.append([item.filename,'check nonempty running text'])
    return results

def title_check(root):
    """Reject stale nonempty Word/PDF titles on new panels. Leave old seals immutable."""
    from zipfile import ZipFile
    from xml.etree import ElementTree as ET
    p=root/'paper.docx'
    if not p.exists():return {}
    with ZipFile(p) as z:
        if 'docProps/core.xml' not in z.namelist():return {}
        props=ET.fromstring(z.read('docProps/core.xml'))
    first=next((s for s in A.extract(p).splitlines() if s.strip()),'')
    norm=lambda x:' '.join(x.split()).casefold()
    values={'word':props.findtext('{http://purl.org/dc/elements/1.1/}title') or ''}
    pdf=root/'paper.pdf'
    if pdf.exists():
        try:r=subprocess.run(['pdfinfo',str(pdf.resolve())],capture_output=True,timeout=30,env={**__import__('os').environ,'LC_ALL':'C'})
        except (OSError,subprocess.TimeoutExpired) as e:raise ValueError('无法核对 PDF 属性') from e
        require(r.returncode==0,'pdfinfo 无法解析稿件')
        values['pdf']=next((s.split(':',1)[1].strip() for s in r.stdout.decode().splitlines() if s.startswith('Title:')),'')
    for kind,value in values.items():
        require(not value or norm(first)==norm(value),kind+' 属性仍为其他题名，请同步主稿首行和文件属性')
    return values

def pending_identity(d):
    """Explicitly reviewed running text can resolve only a matching header/footer hit."""
    from xml.etree import ElementTree as ET
    from zipfile import ZipFile
    hits=json.loads((d/'identity-surfaces.json').read_text())
    if not hits or not (d/'review.json').exists():return hits
    review=json.loads((d/'review.json').read_text())
    checked=review.get('running_text',{})
    policy=review.get('local_review',{})
    if not checked or policy.get('completed') is not True or policy.get('policy_checked') is not True:return hits
    result=[]
    # Snapshot the exact XML text separately, never put contact details in a public log.
    for part,reason in hits:
        if not re.fullmatch(r'word/(header|footer)\d+\.xml',part) or reason!='check nonempty running text':
            result.append([part,reason]);continue
        digest=json.loads((d/'running-digests.json').read_text())[part]
        value=checked.get(part,'')
        if (not value or re.search(r'@|https?://|\d{4}|ORCID|mailto:',value,re.I)
             or hashlib.sha256(value.encode()).hexdigest()!=digest):
            result.append([part,reason])
    return result

def running_digests(p,d):
    from xml.etree import ElementTree as ET
    from zipfile import ZipFile
    parts={}
    with ZipFile(p) as z:
        for item in z.infolist():
            if not re.fullmatch(r'word/(header|footer)\d+\.xml',item.filename):continue
            root=ET.fromstring(z.read(item))
            s=''.join(e.text or '' for e in root.iter() if e.tag.endswith('}t'))
            parts[item.filename]=hashlib.sha256(s.encode()).hexdigest()
    (d/'running-digests.json').write_text(json.dumps(parts))

def triage(name,d,status):
    """Keep transport, upstream validity and manual follow-up separate."""
    result=[]
    if status=='failed':result.append('execution_failed')
    if name=='validate_format':
        out=(d/'stdout.log').read_text()
        if '[MANUAL]' in out:result.append('metadata_manual')
        if '[FAIL]' in out:result.append('format_error')
    if name=='lint_manuscript':
        if (d/'review.json').exists() and any(x.get('status')=='limited' for x in json.loads((d/'review.json').read_text()).get('declarations',[])):
            result.append('limited_evidence')
        if (d/'identity-surfaces.json').exists() and pending_identity(d):result.append('identity_review')
    if name=='profile_data' and status=='findings':
        result.append('distribution_review')
    if name=='check_figure' and 'WARN' in (d/'stdout.log').read_text() and status=='executed':result.append('font_crosschecked')
    if name=='format-checker' and status=='executed' and 'ErrorLevel.WARNING' in (d/'stdout.log').read_text():result.append('bibtex_truncation_checked')
    if re.search(r'(?:Future|Deprecation|Runtime|User)Warning:',(d/'stderr.log').read_text(errors='replace')):result.append('runtime_warning')
    if status=='findings' and not result:result.append('review_output')
    return result
