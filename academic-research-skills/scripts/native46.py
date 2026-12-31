"""V4.6 input contracts for pinned programs. Never mutate a source or its headers."""
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys

import artifact_io as IO

POLICY = 'native-first-7'
MODERN = ('native-first-6', POLICY)
TYPED = ('native-first-5', *MODERN)
GRAPHICS = {'.eps','.svg','.tif','.tiff','.png','.jpeg','.jpg'}
PURE = frozenset({'tabular_profile','missingness_leakage_audit','distribution_sensitivity','eda_analyzer'})
TABLES = {'.csv', '.tsv'}
TEXTS = {'.md','.txt','.markdown','.docx','.pdf'}
ROLES = {'source','manuscript','cover_letter','table','figure','preview','portrait'}
KINDS = {'identifier','text','calendar','numeric'}
META = (r'#\s*File Updated:\s*\d{4}-\d\d-\d\d',r'#\s*Data version\s+\d+(?:\.\d+)*',r'#\s*Site:\s*\S.*')
ID = re.compile(r'(?:^|[_ -])(?:id|identifier|code|zip|postcode|phone|serial|calendar|bitmask|mask|flags)(?:$|[_ -])',re.I)
DIGITS = re.compile(r'[0-9]+')
CALENDAR = re.compile(r'[01xX]{32,}')
NUMBER = re.compile(r'[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?')
SHELL = re.compile(r'^(?:EOF|EOT|END|PY|BASH|SH)\s*(?:;|&&|\|)|^#!\s*/(?:usr/|bin/)|^(?:wf|python3?|bash|zsh|sh|curl|wget|sudo)\s+\S',re.I)
SENSITIVE = re.compile(r'(?:^|[\W_])(?:manuscript|draft|cover[ _-]?letter|title[ _-]?page|paper|submission|authorship)(?:[\W_]|$)|主稿|投稿信|作者声明|题名页',re.I)
SOURCE_NAMES = {'sources','source','refs','references','literature','参考文献','原文'}
NAN = {'nan','na','n/a','null','none','-','.'}

def error(why):
    raise ValueError('原生预检 · '+why)

def declaration(p):
    spec=p.with_name(p.name+'.native.json')
    if spec.is_symlink():
        error('用途声明不允许软链接')
    if not spec.exists():
        return {},None
    if not spec.is_file() or spec.stat().st_size>1024**2:
        error('材料用途声明无效')
    raw=spec.read_bytes()
    d=json.loads(raw)
    if not isinstance(d,dict) or set(d)-{'sha256','role','columns'} or d.get('sha256')!=IO.digest(p):
        error('用途声明需绑定当前输入 SHA-256')
    if not isinstance(d.get('role'),str) or d.get('role') not in ROLES:
        error('未知用途，见 upgrade48.md')
    if (p.suffix.lower() in TABLES)!=(d['role']=='table'):
        error('材料用途与文件类型不符')
    cols=d.get('columns',{})
    if not isinstance(cols,dict) or (cols and d['role']!='table') or any(not isinstance(k,str) or k not in KINDS for k in cols.values()):
        error('列类型应为 identifier、calendar、text 或 numeric')
    return d,hashlib.sha256(raw).hexdigest()

def purpose(p,role):
    suffix=p.suffix.lower()
    if suffix not in TABLES|TEXTS|GRAPHICS:
        return {'purpose':'other'}
    d,side=declaration(p)
    kind=d.get('role')
    if kind in ('figure','preview','portrait') and suffix not in GRAPHICS|{'.pdf'}:
        error('图件用途仅限图片或 PDF')
    if suffix in GRAPHICS:
        if kind not in (None,'figure','preview','portrait'):error('图片用途与扩展名不符')
        if not kind:return {'purpose':'other'}
        return {'purpose':kind,'sidecar_sha256':side}
    protected=bool(SENSITIVE.search(p.stem))
    if protected and kind in ('source','portrait','preview'):
        error('主稿、附信及声明不能用来源标签跳过核查')
    if not kind:
        folders={s.casefold() for s in p.parts[-4:-1]}
        if suffix in TABLES:
            kind='table'
        elif protected:
            kind='cover_letter' if re.search('cover[ _-]?letter|投稿信',p.stem,re.I) else 'manuscript'
        elif (role in {'paper-deep-reading','research-intake','paper-audit','literature-discovery','topic-novelty','citation-audit'}
              and (folders & SOURCE_NAMES or p.stem.lower() in {'source','reference'} or
                   (role=='paper-deep-reading' and p.parent.name.lower()=='downloads' and suffix=='.txt'))):
            kind='source'
        else:
            kind='manuscript'
    result={'purpose':kind,'sidecar_sha256':side}
    if suffix in TABLES:
        result['declared']=d.get('columns',{})
    if kind=='source':
        result['source_review_required']=True
    return result

def _preamble(stream):
    pos=stream.tell()
    first=stream.readline()
    if first.startswith('#'):
        pre=[first,stream.readline(),stream.readline()]
        if all(re.fullmatch(pat,line.strip(),re.I) for pat,line in zip(META,pre)):
            return pre
        # A second explicitly recognized station format. Never strip arbitrary comments.
        if (re.fullmatch(r'#\s*version\s+\d+(?:\.\d+)*',pre[0].strip(),re.I)
                and re.fullmatch(r'#\s*site,\s*[^,]+,\s*[^,]+',pre[1].strip(),re.I)):
            stream.seek(pos)
            return [stream.readline(),stream.readline()]
        if first.startswith('# ') or first.startswith('#\t'):
            error('未知说明头，保留原件并核对来源格式')
    stream.seek(pos)
    return []

def table(p,target,declared):
    """Inspect each row once per invocation. Re-encode only the derived tool view."""
    if p.stat().st_size>512*1024**2:
        error('表格超过原生工具限制，先生成可追溯分片')
    sep='\t' if p.suffix.lower()=='.tsv' else ','
    with p.open(encoding='utf-8-sig',newline='') as src:
        pre=_preamble(src)
        reader=csv.reader(src,delimiter=sep,strict=True)
        names=next(reader,None)
        if not names or len(set(names))!=len(names) or not all(k.strip() for k in names):
            error('表头为空或列名不唯一，先核实原始列名')
        if set(declared)-set(names):
            error('字段声明与表头不一致')
        kinds=[declared.get(key) for key in names]
        ids=[bool(ID.search(key)) for key in names]
        count=0
        for row in reader:
            count+=1
            line=len(pre)+reader.line_num
            if len(row)!=len(names) or (row and SHELL.search(row[0].strip())):
                error(f'第 {line} 行结构异常或含命令文本，隔离原件并回源核对，禁止自动删尾')
            for j,raw in enumerate(row):
                v=raw.strip()
                if not v or kinds[j] in ('text','identifier','calendar'):
                    continue
                if kinds[j] is None:
                    if CALENDAR.fullmatch(v) and (re.search(r'calendar|mask|flag',names[j],re.I)
                                                  or re.search(r'(?:01|10|x).*(?:01|10|x)',v,re.I)):
                        kinds[j]='calendar'
                        continue
                    if ids[j] and DIGITS.fullmatch(v):
                        kinds[j]='identifier'
                        continue
                if NUMBER.fullmatch(v):
                    value=float(v)
                    # Leave enough headroom for squared deviations and sums at 512 MiB.
                    if not math.isfinite(value) or abs(value)>1e145:
                        error(f'第 {line} 行列 {names[j]} 超出安全聚合范围 ±1e145，核对单位、分片或声明文本类型')
                elif (v.lower().lstrip('+-') in ('inf','infinity') or
                      (kinds[j]=='numeric' and v.casefold() not in NAN)):
                    error(f'第 {line} 行列 {names[j]} 无法安全数值聚合')
    if not count:
        error('没有数据行')
    marked=[i for i,k in enumerate(kinds) if k in ('identifier','calendar','text')]
    # A reversible marker prevents inference as float even if quoting is ignored.
    if marked or pre:
        with p.open(encoding='utf-8-sig',newline='') as src,target.open('w',encoding='utf-8',newline='') as dst:
            for _ in pre:
                src.readline()
            if not marked:
                import shutil
                shutil.copyfileobj(src,dst)
            else:
                reader=csv.reader(src,delimiter=sep,strict=True)
                writer=csv.writer(dst,delimiter=sep,lineterminator='\n')
                writer.writerow(next(reader))
                for row in reader:
                    for j in marked:
                        if row[j].strip() and row[j].strip().casefold() not in NAN:
                            row[j]='text:'+row[j]
                    writer.writerow(row)
        view=target
    else:
        view=p
    meta=dict(headers=pre,header_line=len(pre)+1,records=count,
              column_types={k:v for k,v in zip(names,kinds) if v},
              text_marker='text:' if marked else None,
              view_sha256=IO.digest(view),raw_sha256=IO.digest(p))
    return view,meta

def inspect(paths,role,work,tables):
    """No raw data is printed. Keep invalid inputs out of every pinned program."""
    items={};views={};invalid=[]
    for i,p in enumerate(dict.fromkeys(Path(path).resolve() for path in paths)):
        try:
            m=purpose(p,role)
            if tables and m['purpose']=='table':
                v,info=table(p,work/(str(i)+p.suffix.lower()),m['declared'])
                views[p]=v
                m['table']=info
            items[p]=m
        except (ValueError,UnicodeError,csv.Error) as ex:
            invalid.append(dict(path=str(p),sha256=IO.digest(p),reason=str(ex),
                                action='quarantine',retryable=False))
    return items,views,invalid

def runtime():
    """Only pure standard-library tools can use a prior run under an identical runtime."""
    return dict(adapter=IO.digest(Path(__file__)),platform=sys.platform,
                machine=os.uname().machine if hasattr(os,'uname') else os.name,
                host_version=sys.version,host_binary=IO.digest(Path(sys.executable).resolve()))

def outcome(name,code,status,timeout=False):
    if timeout:
        label='timeout'
    elif status=='failed':
        label='transport_or_response_error' if name in {'source_worker','extract_metadata'} else 'execution_failed'
    elif status=='findings':
        label='quality_findings'
    else:
        label='executed'
    return dict(exit=code,kind=label,retryable=label in {'timeout','transport_or_response_error'},
                automatic_retries=0)
