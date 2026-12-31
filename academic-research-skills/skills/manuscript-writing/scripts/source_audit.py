"""Public bibliographic queries only. Never transmit manuscript text, author contact or credentials."""
from pathlib import Path
from datetime import datetime,timezone
from urllib.parse import urlencode,quote
import difflib,hashlib,json,re,subprocess,time,unicodedata
import scientific_story as story

def now():
    return datetime.now(timezone.utc).isoformat()
def norm(s):
    s=unicodedata.normalize('NFKD',re.sub(r'</?(?:sub|sup|i|b)>','',str(s)).lower().replace('ø','o'))
    s=''.join(ch for ch in s if not unicodedata.combining(ch))
    s=re.sub(r'\b3rd ed\b','third edition',s)
    return ' '.join(re.findall(r'[a-z0-9一-龥]+',s))

class NumberingError(ValueError):
    """An explicit list label must agree with the position used for numeric citations."""

_SUPPORT=r'(?:supporting (?:information|materials?)|supplementary (?:information|materials?)|补充材料|补充信息)'
_SUPPORT_HEADING=rf'(?:#+[ \t]*)?{_SUPPORT}[ \t]*[:：]?[ \t]*$'
_LABEL=re.compile(r'^(?:\[(\d+)\]|(\d+)[.)、]|[•●])\s*')
_CITATION=re.compile(r'\[([0-9,; \t–—-]+)\]')
_RANGE=r'(\d+)(?:\s*[–—-]\s*(\d+))?'

def _intervals(group):
    for item in re.split('[,;]',group):
        match=re.fullmatch(_RANGE,item.strip())
        if not match:return
        yield int(match[1]),int(match[2] or match[1])

def records(text, *, replay_legacy=False):
    """Recreate pre-4.9 native input files only when validating historical receipts."""
    h=re.search(r'(?im)^\s*(?:#+\s*)?(?:\d+[ .]*)?(?:references|bibliography|参考文献)\s*[:：]?\s*$', text)
    if not h:raise ValueError('无法识别参考文献区，请提供逐条原文及正文清单')
    body=text[:h.start()]
    out=[];labels=[]
    for line in text[h.end():].splitlines():
        line=line.strip()
        if (not replay_legacy and re.match(_SUPPORT_HEADING,line,re.I)) or re.match(r'(?i)^(?:data and code availability|appendi(?:x|ces)\b|supplementary material|figures?(?: and tables?| legends?| captions?)?$|附录|致谢|表格)',line):break
        if not line:continue
        numbered=_LABEL.match(line)
        clean=line[numbered.end():].strip() if numbered else line
        if not numbered and out and not (not replay_legacy and labels[-1] and _vancouver(clean)) and not re.search(r'(?:\((?:19|20)\d\d[a-z]?\)|\b(?:19|20)\d\d[a-z]?\.\s+[“"])',clean[:700]):
            out[-1]+=' '+clean
        else:
            label=(numbered[1] or numbered[2]) if numbered and not replay_legacy else None
            if label and (int(label)!=len(out)+1 or not clean):
                raise NumberingError(f'参考文献序号或条目异常，预期 {len(out)+1}，实际 {label}')
            labels.append(label)
            out.append(clean)
    if not out:raise ValueError('没有可核查引文')
    if any(labels) and not all(labels):
        raise NumberingError('参考文献存在无法对应序号的条目')
    return body,[parse(i,r,body,numbered=bool(labels[i-1])) for i,r in enumerate(out,1)]

def _vancouver(raw):
    """Recognize a publication year after the title, excluding dates in URLs and access notes."""
    author,sep,rest=raw.partition('. ')
    if not sep or not author.strip():return
    # Do not reinterpret an author-year entry with a year in its publication details.
    if re.search(r'\((?:19|20)\d{2}[a-z]?\)\.?\s|\b(?:19|20)\d{2}[a-z]?\.\s+[“"]',raw):return
    date=re.search(r'[.;]\s+((?:19|20)\d{2}[a-z]?)(?=[;.]|\s+\[cited\b|$)',rest,re.I)
    if not date:return
    before=rest[:date.start()].strip()
    title,sep,venue=before.partition('. ')
    if not sep:
        # Question titles may contain a subtitle. Only split at a terminal
        # question/exclamation mark when there was no period before the venue.
        parts=re.split(r'(?<=[?!])\s+',before,maxsplit=1)
        if len(parts)==2:title,venue=parts
        elif rest[date.start()]!=';':return
    title=re.sub(r'\s+\[(?:dissertation|thesis|dataset|internet)\]$','',title,flags=re.I)
    if not title:return
    return author.strip(),date[1],title,(venue+' '+rest[date.start():]).strip()

def parse(i,r,body,*,numbered=False):
    m=re.search(r'\(((?:19|20)\d{2}[a-z]?)\)\.?\s*',r)
    if not m:
        m=re.search(r'\b((?:19|20)\d{2}[a-z]?)\.\s+(?=[“"])',r)
    author=r[:m.start()].strip() if m else ''
    author=author.removeprefix('[DATASET] ')
    tail=r[m.end():] if m else r
    year=m[1] if m else ''
    first=author.split(',')[0].strip(' .')
    parts=re.split(r'(?<!: 1)(?<!: 2)(?<!: 3)(?<!: 4)\.\s+',tail,maxsplit=1)
    title, pub=parts[0],parts[1] if len(parts)==2 else ''
    if tail.startswith(('“','"')) and re.search('[”"]',tail[1:]):
        title,pub=re.split('[”"]',tail[1:],maxsplit=1)
        title=title.rstrip('.')
        pub=pub.strip()
    vancouver=_vancouver(r) if numbered else None
    if vancouver:
        author,year,title,pub=vancouver
        first=''  # Numeric references are linked by label, never by prose containing a year.
    doi=re.search(r'(?i)10\.\d{4,9}/[^\s]+',r)
    hits=[]
    first=first.replace('’',chr(39))
    for j,line in enumerate(body.splitlines(),1):
        offset=0
        for s in re.split(r'(?<=[.!?])\s+(?=[A-Z])',line):
            if vancouver:
                start=line.index(s,offset)
                offset=start+len(s)
                for group in _CITATION.finditer(s):
                    if any(low<=i<=high for low,high in _intervals(group[1])):
                        hits.append(dict(line=j,column=start+group.start()+1,text=s.strip()))
                continue
            cited=first and re.search(r'(?i)(?<!\w)'+re.escape(first)+r'[^;()]{0,72}\(?'+year+r'\b',s.replace('’',"'"))
            numeric=any(int(a)<=i<=int(b or a) for g in re.findall(r'\[([0-9,; –-]+)\]',s) for a,b in re.findall(r'(\d+)(?:\s*[–-]\s*(\d+))?',g))
            if cited or numeric:hits.append(dict(line=j,text=s.strip()))
    row=dict(id=i,raw=r,authors=author,year=year,title=title,publication=pub,doi=doi[0].rstrip('.,;') if doi else '',claims=hits)
    if vancouver:row['style']='vancouver'
    return row
def extract(path):
    path=Path(path)
    if path.suffix.lower()=='.docx':
        import zipfile,xml.etree.ElementTree as ET
        ns='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
        with zipfile.ZipFile(path) as z:
            if z.getinfo('word/document.xml').file_size>64*1024**2:raise ValueError('文件过大')
            root=ET.fromstring(z.read('word/document.xml'))
        return '\n'.join(''.join(x.text or '' for x in p.iter(ns+'t')) for p in root.iter(ns+'p'))
    return path.read_text(encoding='utf-8-sig')
def get(url):
    row={'url':url,'at':now()}
    try:
        r=subprocess.run(['curl','-q','--silent','--show-error','--max-time','14','--max-filesize','4000000','-w','\n%{http_code}',url],capture_output=True,timeout=17)
        raw,_,code=r.stdout.rpartition(b'\n')
        row.update(http=code.decode(),sha256=hashlib.sha256(raw).hexdigest())
        if code==b'200':return row,json.loads(raw)
        row['error']=r.stderr.decode(errors='replace')[:120] or code.decode()
    except (ValueError,OSError,subprocess.SubprocessError) as e:row['error']=str(e)[:120]
    return row,{}
def flatten(d):
    if 'display_name' in d:
        loc=d.get('primary_location') or {}
        idx=d.get('abstract_inverted_index') or {}
        return dict(title=d.get('title') or '',authors=[a['author']['display_name'] for a in d.get('authorships',[])],publication=(loc.get('source') or {}).get('display_name'),year=d.get('publication_year'),doi=(d.get('doi') or '').replace('https://doi.org/',''),url=loc.get('landing_page_url'),pdf=(d.get('open_access') or {}).get('oa_url'),abstract=' '.join(w for _,w in sorted((n,w) for w,positions in idx.items() for n in positions))[:6000],pages=d.get('biblio'))
    return dict(title=' '.join(d.get('title') or []),authors=[' '.join([a.get('given',''),a.get('family',a.get('name',''))]).strip() for a in d.get('author',[])],publication=(d.get('container-title') or [d.get('publisher','')])[0],year=(d.get('published',{}).get('date-parts') or [[None]])[0][0],doi=d.get('DOI',''),url=d.get('URL'),pdf=next((l['URL'] for l in d.get('link',[]) if l.get('content-type')=='application/pdf'),None),abstract=re.sub('<[^>]*>','',d.get('abstract',''))[:6000],pages=[d.get(k) for k in ('volume','issue','page','article-number')])
def query(ref):
    title=ref['title']
    if '@' in title or len(title)>450 or not re.search(r'(?:19|20)\d{2}',ref['raw']):
        return dict(ref=ref,attempts=[dict(at=now(),error='manual metadata review required')],candidates=[])
    cr='https://api.crossref.org/works'
    oa='https://api.openalex.org/works'
    plan=[cr+'?'+urlencode({'query.title':title,'rows':4}),oa+'?'+urlencode({'filter':'title.search:'+title,'per_page':4})]
    if ref['doi']:plan.insert(0,cr+'/'+quote(ref['doi'],safe='/'))
    results=[]; attempts=[]
    for url in plan:
        log,data=get(url);attempts.append(log)
        msg=data.get('message') or {}
        rows=data.get('results') or (msg.get('items') if 'items' in msg else ([msg] if msg.get('DOI') else []))
        for x in rows or []:
            row=flatten(x)
            row['similarity']=round(difflib.SequenceMatcher(None,norm(row['title']),norm(title)).ratio(),3)
            row['via']=url
            results.append(row)
        time.sleep(.35)
    return dict(ref=ref,attempts=attempts,candidates=sorted(results,key=lambda r:-r['similarity']))
def collect(paper,folder):
    _,refs=records(extract(paper))
    dest=Path(folder);dest.mkdir(exist_ok=True,parents=True)
    for r in refs:
        p=dest/f"{r['id']:03}.json"
        if p.exists():
            cached=json.loads(p.read_text())
            if cached['ref']==r and cached.get('attempts'):
                age=(datetime.now(timezone.utc)-datetime.fromisoformat(cached['attempts'][0]['at'])).total_seconds()
                if 0<=age<=7*86400:continue
            p.rename(p.with_suffix('.'+str(time.time_ns())+'.previous'))
        item=query(r)
        p.write_text(json.dumps(item,ensure_ascii=False,indent=2))
        if __name__=='__main__':print(r['id'],[a.get('http') for a in item['attempts']],len(item['candidates']),flush=True)
if __name__=='__main__':
    import sys
    collect(*sys.argv[1:])

def _vancouver_authors_match(raw,authors):
    """Match displayed names in order. An abbreviated list must omit at least one author."""
    if not authors or not all(isinstance(a,str) and a.strip() for a in authors):return False
    shown=[a.strip() for a in raw.split(',')]
    abbreviated=shown[-1].casefold().rstrip('.')=='et al'
    if abbreviated:shown.pop()
    if not shown or (len(shown)>=len(authors) if abbreviated else len(shown)!=len(authors)):return False
    for rendered,source in zip(shown,authors):
        if norm(rendered) and norm(rendered)==norm(source):continue  # e.g. institutions
        family,_,initials=rendered.rpartition(' ')
        if not family or not re.fullmatch(r'[A-ZÀ-Þ]+(?:[-‐‑][A-ZÀ-Þ]+)*',initials):return False
        if ',' in source:
            surname,given=source.split(',',1)
            if norm(surname)!=norm(family):return False
        else:
            n=len(norm(family).split())
            words=norm(source).split()
            if not n or len(words)<=n or norm(' '.join(words[-n:]))!=norm(family):return False
            given=' '.join(words[:-n])
        expected=''.join(w[0] for w in norm(given).split())
        if expected!=''.join(norm(initials).split()):return False
    return True

def _author_year_issues(raw,authors):
    issues=[]
    def tokens(v):
        return norm(v or '').split()
    # Parse last names by splitting on the end of an initials block.
    surnames=[s.strip(' ,&.').split(',')[0].strip() for s in re.split(r'(?<=\.),\s*',raw) if s.strip(' ,&.')]
    initial=r'(?:[A-ZÀ-Þ]\.(?:\s*[-‐‑‒–—]\s*[A-ZÀ-Þ]\.)?\s*)+'
    truncated=bool(re.search(r',\s*et al\.$',raw))
    if truncated or re.search(r',\s*and\s+[^,]+,\s*'+initial+r'$',raw):
        pairs=re.split(r'(?<=\.),\s*(?:and\s+)?',re.sub(r',\s*et al\.$','',raw))
        surnames=[x.partition(',')[0].strip() for x in pairs]
        pieces=[x.partition(',')[2].strip() for x in pairs]
        if any(not re.fullmatch(initial,piece) for piece in pieces):issues.append('authors')
    elif ',' in raw and re.search(r'\band\s+'+initial,raw):
        primary,others=raw.split(',',1)
        pieces=re.split(r',\s*(?:and\s+)?|\s+and\s+',others.strip())
        surnames=[primary]+[re.sub('^'+initial,'',x).strip(' .') for x in pieces[1:]]
    else:pieces=[]
    if pieces:
        # Compare available initials as well, including authors sharing a surname.
        for piece,name,family in zip(pieces,authors,surnames):
            prefix=re.match(initial,piece)
            if not prefix:continue
            want=''.join(norm(x) for x in re.findall(r'([A-ZÀ-Þ])\.',prefix.group()))
            given=name.split(',',1)[1] if ',' in name else ' '.join(tokens(name)[:-len(tokens(family))])
            actual=''.join(t[0] for t in tokens(given))
            if not actual.startswith(want):issues.append('authors')
    if not authors or not surnames:issues.append('authors')
    else:
        for i,s in enumerate(surnames):
            index=(-1 if '...' in raw and i==len(surnames)-1 else i)
            if index>=len(authors) or not (' '+norm(authors[index].split(',')[0])).endswith(' '+norm(s)):
                issues.append('authors');break
        if truncated and len(surnames)>=len(authors):issues.append('authors')
        if not truncated and '...' not in raw and len(surnames)!=len(authors):issues.append('authors')
    return issues

# Candidate records must still be compared with the paper and the source itself.
def differences(r,c):
    issues=[]
    def tokens(v):
        return norm(v or '').split()
    def same(a,b):
        return ''.join(tokens(a))==''.join(tokens(b))
    # Recover question titles in older ledgers without changing frozen lookup keys.
    if not same(r['title'],c['title']):
        parts=re.split(r'(?<=[?!])\s+',r['title'],maxsplit=1)
        if len(parts)==2 and same(parts[0],c['title']) and norm(c.get('publication') or '') in norm(parts[1]):
            r=dict(r,title=parts[0],publication=parts[1]+' '+r['publication'])
        else:issues.append('title')
    if str(c.get('year'))!=r['year'][:4]:issues.append('year')
    authors=c.get('authors') or []
    raw=r['authors'].replace('…','...').replace('’',"'")
    if r.get('style')=='vancouver':
        if not _vancouver_authors_match(raw,authors):issues.append('authors')
    else:issues.extend(_author_year_issues(raw,authors))
    if not c.get('publication') or norm(c['publication']) not in norm(r['publication']):issues.append('venue')
    if r['doi'] and r['doi'].lower()!=(c.get('doi') or '').lower():issues.append('doi')
    if not c.get('doi'):issues.append('doi_unresolved')
    if not r['claims']:issues.append('unmapped')
    return list(dict.fromkeys(issues))

def public_text(url,folder):
    """Read a public page, validating each redirect before making another request."""
    import socket,ipaddress,shutil
    from urllib.parse import urlsplit
    from html.parser import HTMLParser
    row=dict(url=url,at=now(),status='unavailable',hops=[])
    try:
        visited=set()
        for _ in range(6):
            u=urlsplit(url)
            if (u.scheme!='https' or not u.hostname or u.username is not None or
                u.password is not None or u.port not in (None,443) or url in visited or
                any(c in url for c in ('\\','\r','\n','\t',' '))):
                row['reason']='invalid_or_repeated_url'
                return row
            visited.add(url)
            host=u.hostname.encode('idna').decode()
            if not re.fullmatch('[a-zA-Z0-9.-]+',host):return row
            ips=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
            if not ips or any(not ipaddress.ip_address(ip[4][0]).is_global for ip in ips):
                row['reason']='nonpublic_address'
                return row
            ip=ips[0][4][0]
            if ':' in ip:ip='['+ip+']'
            r=subprocess.run(['curl','-q','-g','-sSf','--proto','=https','--resolve',host+':443:'+ip,
                              '--max-time','12','--max-filesize','30000000','-w','\n%{http_code}\n%{redirect_url}','--',url],
                              capture_output=True,timeout=16)
            raw,status,nxt=r.stdout.rsplit(b'\n',2)
            row['http']=status.decode()
            row['hops'].append(dict(host=host,http=row['http']))
            if r.returncode:return row
            if status in (b'301',b'302',b'303',b'307',b'308') and nxt:
                url=nxt.decode()
                continue
            if status!=b'200':return row
            break
        else:
            row['reason']='redirect_limit'
            return row
        if raw.startswith(b'%PDF'):
            if not shutil.which('pdftotext'):return row
            result=subprocess.run(['pdftotext','-','-'],input=raw,capture_output=True,timeout=25)
            text=result.stdout.decode(errors='replace')
        else:
            class Visible(HTMLParser):
                def __init__(self):
                    super().__init__()
                    self.hidden=0
                    self.chunks=[]
                def handle_starttag(self,t,a):
                    if t in ('script','style','noscript','svg'):self.hidden+=1
                def handle_endtag(self,t):
                    if t in ('script','style','noscript','svg'):self.hidden=max(0,self.hidden-1)
                def handle_data(self,data):
                    if not self.hidden:self.chunks.append(data)
            parser=Visible()
            parser.feed(raw.decode(errors='replace'))
            text=' '.join(parser.chunks)
        if len(text.strip())>300:
            dest=Path(folder)/(hashlib.sha256(raw).hexdigest()+'.txt')
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_text(text,encoding='utf-8')
            row.update(status='inspect_content',path=str(dest.resolve()),sha256=hashlib.sha256(dest.read_bytes()).hexdigest())
    except (OSError,ValueError,subprocess.SubprocessError,IndexError):pass
    return row

def coverage(text):
    """Second pass from body to entries, independent of the reference count."""
    body,refs=records(text)
    missing=[]
    ambiguous=[]
    years=r'(?:19|20)\d{2}[a-z]?'
    name=r"[A-ZÀ-Þ][^\W\d_]*(?:[’'‐-][^\W\d_]+)*"
    keys={}
    for r in refs:
        k=(norm(r['authors'].split(',')[0]),r['year'])
        keys.setdefault(k,[]).append(r['id'])
    def match(raw,y,line):
        raw=re.sub(r'^(?:see also|see|e\.g\.|cf\.|如|例如)[, ]+','',raw.strip(),flags=re.I)
        raw=re.sub(r'\s+(?:et al\.?|and\b|&).*','',raw).split(',')[0]
        if not raw or not re.search(r'[A-ZÀ-Þ\u4e00-\u9fff]',raw):return
        n=norm(raw)
        ids=[i for (surname,year),indices in keys.items() if year==y and surname
             and (n==surname or n.endswith(' '+surname)) for i in indices]
        if not ids:missing.append(dict(line=line,key=raw+' '+y))
        elif len(ids)>1:ambiguous.append(dict(line=line,key=raw+' '+y,ids=ids))
    for j,line in enumerate(body.splitlines(),1):
        for group in _CITATION.findall(line):
            if not re.search(r'\d',group):continue
            intervals=sorted(_intervals(group))
            if len(intervals)!=len(re.split('[,;]',group)) or any(not 1<=l<=h<=len(refs) for l,h in intervals):
                missing.append(dict(line=j,key=group))
            elif any(h>=next_l for (_,h),(next_l,_) in zip(intervals,intervals[1:])):
                ambiguous.append(dict(line=j,key=group))
        for group in re.findall(r'\(([^()\n]{1,800})\)',line):
            for part in re.split(r';|(?<=\d),\s+(?=[A-Z])',group):
                m=re.match(r'([^\d]{1,130}?)\s*,?\s+('+years+r')\b',part.strip())
                if m and (re.search(r'\bet al\b|&|\band\b|,$',m[1]) or
                          re.fullmatch(name+r'(?: '+name+r')?',m[1])):
                    if not re.match(r'^(?:Figure|Table|Appendix|Test Set)\b',m[1]):match(m[1],m[2],j)
        for m in re.finditer(r'('+name+r'(?:\s+(?:et al\.?|(?:and|&) '+name+r'))?)\s*\(('+years+r')\)',line):
            match(m[1],m[2],j)
    appendix=text[len(body):]
    split=re.split(rf'(?im)^\s*(?:{_SUPPORT_HEADING}|(?:#+\s*)?(?:appendi(?:x|ces)\b|附录|data and code availability))',appendix,maxsplit=1)
    dois=sorted({x.rstrip('.,;)').lower() for x in re.findall(r'10\.\d{4,9}/[^\s<>"\]]+',split[-1] if len(split)>1 else '')})
    return dict(count=len(refs),missing=missing,ambiguous=ambiguous,uncited=[r['id'] for r in refs if not r['claims']],appendix_dois=dois)
