"""Evidence-bound claim review. Matching text is necessary, never a semantic verdict."""
from pathlib import Path
from urllib.parse import quote, urlencode
import json, re, unicodedata, hashlib, datetime
import source_audit as A
from decimal import Decimal, DecimalException, localcontext, ROUND_HALF_UP

AXES=('object','endpoint','direction','denominator','scope')
VENUE=('section','invitation','deadline','fees','ai','data','eligibility')
def norm(s):
    return ''.join(unicodedata.normalize('NFKC',str(s)).casefold().replace('\xad','').split())

def anchor(row,claim):
    fields=[row['id'],row['raw'],claim['line'],claim['text'],
            [(e['file']['sha256'],e.get('source_id'),e['quote'],e['locator']) for e in claim['evidence']]]
    if 'column' in claim:fields.append(dict(column=claim['column']))
    if claim.get("derived_percentages"):fields.append(claim["derived_percentages"])
    return hashlib.sha256(json.dumps(fields,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def template():
    return {k:dict(claim='',source='',relation='unknown',reason='') for k in AXES}

def metadata_status(ref):
    """Send only a published DOI or a bibliographic title. Never send manuscript sentences."""
    doi=str(ref.get('doi') or '').strip()
    if doi:
        if not re.fullmatch(r'10\.\d{4,9}/[^\s?#@]+',doi,re.I):
            return dict(status='invalid_doi',attempts=[])
        encoded=quote(doi,safe='/')
        urls=['https://api.crossref.org/works/'+encoded,'https://api.openalex.org/works/https://doi.org/'+encoded]
    else:
        title=ref.get('title','')
        if not title or len(title)>450 or '@' in title or '\n' in title:
            return dict(status='title_review_required',attempts=[])
        urls=['https://api.openalex.org/works?'+urlencode({'filter':'title.search:'+title,'per_page':4}),
              'https://api.crossref.org/works?'+urlencode({'query.title':title,'rows':4})]
    attempts=[];matches=[]
    for url in urls:
        log,data=A.get(url);attempts.append(log)
        if not isinstance(data,dict) or log.get('http')!='200':continue
        msg=data.get('message',data)
        if not isinstance(msg,dict):continue
        records=msg.get('items',msg.get('results',[msg]))
        if not isinstance(records,list):continue
        for record in records:
            if not isinstance(record,dict):continue
            try:m=A.flatten(record)
            except (TypeError,KeyError,IndexError,AttributeError):continue
            if doi and norm(m.get('doi'))!=norm(doi):continue
            if not doi and norm(m['title'])!=norm(ref['title']):continue
            changes={k:record[k] for k in ('update-to','updated-by','is-retracted','is_retracted','has-update','relation') if record.get(k)}
            m={k:m.get(k) for k in ('doi','title','authors','year','publication','url')}
            related=changes.pop('relation',{}) or {}
            if isinstance(related,dict):
                for name,items in related.items():
                    if re.search('retract|correct|update|errat|withdraw|concern',name,re.I):changes[name]=items
            matches.append(dict(source=url,metadata=m,relations=related,changes=changes,
                                retracted=bool(record.get('is_retracted') or record.get('is-retracted') or
                                    re.search('retract',json.dumps(changes),re.I))))
    if doi and not matches:
        url='https://api.datacite.org/dois/'+encoded
        log,data=A.get(url);attempts.append(log)
        obj=(data.get('data') or {}).get('attributes') or {}
        if norm(obj.get('doi'))==norm(doi) and obj.get('titles'):
            m=dict(doi=obj['doi'],title=obj['titles'][0]['title'],year=obj.get('publicationYear'),
                   authors=[x.get('name') for x in obj.get('creators',[])],publication=obj.get('publisher'),url=obj.get('url'))
            changes={x.get('relationType'):x.get('relatedIdentifier') for x in obj.get('relatedIdentifiers',[])
                     if re.search('version|obsolet|retract|correct|update',x.get('relationType',''),re.I)}
            versions={k:v for k,v in changes.items() if 'version' in k.lower()}
            changes={k:v for k,v in changes.items() if k not in versions}
            matches.append(dict(source=url,metadata=m,changes=changes,relations=versions,
                                retracted=bool(re.search('retract',json.dumps(changes),re.I))))
    alarm=any(x['retracted'] for x in matches)
    return dict(status='retraction_signal' if alarm else 'review_changes' if any(x['changes'] for x in matches) else
                'matched_metadata_only' if matches else 'unverified',matches=matches,attempts=attempts)

_NUMBER=r'[-+]?\d+(?:\.\d+)?'
_PERCENT=r'(?<![+\-\d.])'+_NUMBER+r'\s*[%％]'

def verify_percent(claim,display):
    """Recompute only two explicit formulas. The surrounding semantic checks still apply."""
    proofs=claim.get('derived_percentages',[])
    if not isinstance(proofs,list):return False
    matching=[p for p in proofs if isinstance(p,dict) and norm(p.get('display',''))==norm(display)]
    if len(matching)!=1 or not re.fullmatch(_PERCENT,display):return False
    proof=matching[0];method=proof.get('method')
    operands=proof.get('operands');evidence=claim.get('evidence',[])
    if not isinstance(operands,list) or len(operands)!={'relative_change':2,'ratio_of_means_change':4}.get(method if isinstance(method,str) else ''):return False
    values=[]
    try:
        for item in operands:
            if not isinstance(item,dict):return False
            idx=item.get('evidence');raw=str(item.get('value',''))
            if type(idx) is not int or not 0<=idx<len(evidence) or len(raw)>24 or not re.fullmatch(_NUMBER,raw):return False
            entry=evidence[idx]
            if entry.get('kind')!='fulltext' or raw not in re.findall(r'(?<![+\-\d.])'+_NUMBER+r'(?!\d|\.\d)',entry['quote'].replace('−','-')):return False
            values.append(Decimal(raw))
        with localcontext() as ctx:
            ctx.prec=80
            ratio=values[0]/values[1] if len(values)==2 else (values[0]/values[1])/(values[2]/values[3])
            expected=Decimal(norm(display)[:-1])
            return ((ratio-1)*100).quantize(expected,rounding=ROUND_HALF_UP)==expected
    except (DecimalException,KeyError,ValueError,TypeError):return False

def warnings(claim):
    text=claim['text'];source=' '.join(e.get('quote','') for e in claim.get('evidence',[]))
    flags=[]
    reported={norm(v) for v in re.findall(_PERCENT,source.replace('−','-'))}
    for x in re.findall(_PERCENT,text.replace('−','-')):
        if norm(x) not in reported and not verify_percent(claim,x):flags.append('percentage_without_source')
    pairs=[(r'accuracy (?:improve|gain|increase)|(?:increase|improve)\w* (?:in )?accuracy|准确率(?:增加|上升|提升|提高)',r'disagree|inconsisten|不一致|分歧'),
           (r'caus(?:e[sd]?|al)|导致|因果效应',r'non.causal|cannot (?:establish|infer) caus|correlation only|不能推断因果'),
           (r'improv(?:ed|es|ement)|显著提高',r'no (?:significant )?improvement|did not improve|未显著提高')]
    for a,b in pairs:
        if re.search(a,text,re.I) and re.search(b,source,re.I) and not re.search(b,text,re.I) and not re.search(
                r'(?i)(?:no|not|never|cannot|without) (?:a |an |significant )?(?:improv|infer|caus|accurac)|cannot be inferred|未(?:显著)?提高|不能推断',text):
            flags.append('possible_endpoint_or_direction_conflict')
    return sorted(set(flags))

def semantic_gaps(row,claim):
    # No silent inference from a similarity score, an abstract or a successful lookup.
    evidence=claim.get('evidence',[])
    if not evidence or any(e.get('kind')!='fulltext' for e in evidence):return ['no_fulltext']
    check=claim.get('comparison') or {}
    errors=warnings(claim)
    if claim.get('support_anchor')!=anchor(row,claim):errors.append('unbound_claim_or_quote')
    quotes=[norm(e['quote']) for e in evidence];seen=set()
    anchors_used=set()
    for k in AXES:
        x=check.get(k) or {}
        reason=norm(x.get('reason',''));a=norm(x.get('claim',''));b=norm(x.get('source',''))
        relation=x.get('relation')
        if len(reason)<8 or reason in seen:errors.append(k+':reason')
        seen.add(reason)
        if relation=='not_applicable' and k in ('direction','denominator'):
            if k=='direction' and re.search(r'increas|decreas|gain|loss|improv|higher|lower|增加|减少|降低|提升|提高',claim['text'],re.I):
                errors.append(k+':required')
            if k=='denominator' and re.search(r'[%％]|\bper\b|比例|分母',claim['text']):errors.append(k+':required')
            continue
        anchors_used.add((a,b))
        if relation not in ('matches','narrower') or len(a)<2 or len(b)<2 or a not in norm(claim['text']) or not any(b in q for q in quotes):
            errors.append(k+':scope_or_anchor')
    if len(anchors_used)<3:errors.append('distinct_scope_anchors_required')
    return sorted(set(errors))

def fresh(ts,days=7):
    try:return 0<=(datetime.datetime.now(datetime.timezone.utc)-datetime.datetime.fromisoformat(ts)).total_seconds()<=days*86400
    except (ValueError,TypeError):return False

def source_status(row,evidence):
    """Require a dated, source-linked correction/retraction screen for this exact edition."""
    record=row.get('edition_check') or {}
    if record.get('status') not in ('checked','correction_accounted_for'):return False
    src=record.get('record') or {}
    ident=row['metadata'].get('doi') or row['metadata'].get('identifier')
    if not ident or record.get('source_id')!=ident or not fresh(src.get('at')):return False
    if not (src.get('official') and len(record.get('reason','').strip())>=8):return False
    evidence(src)
    if norm(ident) not in norm(src['url']+' '+src['quote']) and norm(row['metadata']['title']) not in norm(src['quote']):return False
    notices=row.get('live_metadata') or {}
    if not notices.get('attempts') or not all(fresh(i.get('at')) for i in notices['attempts']):return False
    if notices.get('status')=='unverified' and not record.get('fallback_reason'):return False
    if notices.get('status') not in ('matched_metadata_only','review_changes','unverified'):return False
    if notices.get('status')=='retraction_signal':return False
    if notices.get('status')=='review_changes':
        if record.get('status')!='correction_accounted_for' or not record.get('correction') or not record.get('impact'):return False
        evidence(record['correction'])
        if not fresh(record['correction'].get('at')):return False
    return True

def same_target(target,venue,strict=True):
    fields={'journal':'journal','type':'article_type','section':'section','collection':'collection','route':'route'}
    return all(bool(target.get(a)) and target[a]==venue.get(b) for a,b in fields.items()
               if strict or a in ('journal','type') or a in target)

def venue_gaps(v):
    rules=v.get('rules',[]);fields=v.get('policy_checks') or {};errors=[]
    reasons=set()
    topics={'fees':r'fee|charge|cost|APC|费用|免费|版面费','ai':r'\bAI\b|artificial intelligence|generative|人工智能',
            'data':r'data|code|数据|代码','eligibility':r'eligib|submission|author|scope|投稿|资格|作者|范围',
            'invitation':r'invit|open|regular|邀请|公开|常规','deadline':r'deadline|closing|rolling|regular|截止|常规|滚动'}
    for name in VENUE:
        row=fields.get(name) or {};index=row.get('rule')
        if type(index)!=int or not 0<=index<len(rules) or not fresh(rules[index].get('at')):
            errors.append(name+':missing_rule');continue
        rule=rules[index]
        if not rule.get('official') or not row.get('excerpt') or norm(row['excerpt']) not in norm(rule['quote']):
            errors.append(name+':unbound')
        if row.get('status')!='verified' or len(row.get('basis','').strip())<8:
            errors.append(name+':not_checked')
        reason=norm(row.get('basis',''))
        if reason in reasons:errors.append(name+':reused_reason')
        reasons.add(reason)
        if name in topics and not re.search(topics[name],row.get('excerpt',''),re.I):errors.append(name+':topic')
        if name=='deadline' and v.get('route')=='special':
            dt=datetime.datetime.fromisoformat(v['deadline'])
            labels=[dt.date().isoformat(),dt.strftime('%B %d, %Y'),dt.strftime('%d %B %Y'),dt.strftime('%d %b %Y'),
                    f'{dt.year}年{dt.month}月{dt.day}日',dt.strftime('%B ')+str(dt.day)+dt.strftime(', %Y'),str(dt.day)+dt.strftime(' %B %Y')]
            if not any(norm(q) in norm(row['excerpt']) for q in labels):errors.append('deadline:not_in_rule')
        if name=='section' and norm(v.get('section','')) not in norm(row['excerpt']):errors.append('section:mismatch')
        if name=='deadline' and v.get('route')=='special' and row.get('value')!=v.get('deadline'):errors.append('deadline:mismatch')
    return errors

def anchors(ledger):
    return [dict(id=x['id'],line=c['line'],support_anchor=anchor(x,c),signals=warnings(c),
                 **({'column':c['column']} if 'column' in c else {}))
            for x in ledger['rows'] for c in x['claims'] if c.get('evidence')]

def evaluate(rows,evidence):
    problems=[]
    for row in rows:
        if row['identity']!='verified' or not source_status(row,evidence):
            problems.append(dict(id=row['id'],reason=['edition_or_retraction_unverified']))
        for c in row['claims']:
            problems_here=semantic_gaps(row,c) if c['status']=='supported' else ['full_support_unverified']
            if problems_here:problems.append(dict(id=row['id'],line=c['line'],reason=problems_here))
    return problems
