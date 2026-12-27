"""Deterministic exploratory screens. No significance tests, causal claims or model selection."""
from collections import Counter, defaultdict
import csv
import json
import math
from pathlib import Path
import re
import statistics

MAX_ROWS = 100000
MAX_BYTES = 12 * 1024 * 1024
MAX_COLUMNS = 120
MAX_CASES = 12


def number(x):
    try:
        z = float(x)
        return z if math.isfinite(z) else None
    except (ValueError, TypeError, OverflowError):
        return None


def key(name):
    return re.sub(r'[^\w一-龥]+', '_', str(name).lower()).strip('_')


def first(keys, aliases):
    return next((k for k in aliases.split() if k in keys), None)


def tables(path):
    """Keep row identities, including for nested JSON arrays; never mix tables."""
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("超出自动扫描范围，另做分块复算")
    with path.open(encoding='utf-8-sig', newline='') as f:
        suffix = path.suffix.lower()
        if suffix in {'.csv', '.tsv'}:
            reader = csv.DictReader(f, delimiter='\t' if suffix == '.tsv' else ',')
            names = reader.fieldnames or []
            if not names or len(names) > MAX_COLUMNS or len(set(map(key,names))) != len(names):
                raise ValueError("表头缺失、冲突或过宽")
            rows = []
            for row in reader:
                if len(rows) >= MAX_ROWS or None in row:
                    raise ValueError("行数或字段超限，需独立复算")
                rows.append(row)
            yield '$', rows
        elif suffix == '.jsonl':
            yield '$', [json.loads(line) for line in f if line.strip()]
        else:
            data = json.load(f)
            def walk(x, name):
                if isinstance(x, list) and x and isinstance(x[0], dict):
                    yield name, x
                elif isinstance(x, dict):
                    for k,v in x.items():
                        yield from walk(v, name+'.'+k)
            yield from walk(data, '$')


def screen(raw, cutoffs=(), mapping=None):
    if not raw or len(raw)>MAX_ROWS or not all(isinstance(x,dict) for x in raw):
        raise ValueError("无可审查记录或行数超限")
    fields = {key(k) for r in raw for k in r}
    if len(fields)>MAX_COLUMNS:
        raise ValueError("字段过多，需指定分析子表")
    mapping = mapping or {}
    def col(role, aliases):
        if mapping.get(role):
            return key(mapping[role]) if key(mapping[role]) in fields else None
        return first(fields, aliases)
    rows = [{key(k):v for k,v in r.items()} for r in raw]
    ident = col('id','case_id sample_id record_id id site_id 样本编号 编号')
    complete = col('eligible','eligible included 纳入')
    ref = col('reference','y_true actual reference truth observed 实际值 参考值')
    pred = col('prediction','y_pred prediction predicted 预测值 下界')
    alternative_ref = col('alternative_reference','alternative_reference secondary_reference 备选参考值')
    group = col('group','group subgroup site region cohort period season domain category stratum split 组别 地区 时期')
    base = col('baseline','baseline before control old baseline_score old_score 对照 基线')
    new = col('alternative','alternative after treatment new proposed new_score 干预 新方法')
    events = []
    def add(kind, **facts):
        events.append(dict(kind=kind, **facts))
    def name(i):
        return str(rows[i].get(ident) or f'row-{i+1}')[:96]
    ids = list(range(len(rows)))
    if ident:
        duplicate = len(ids)-len(set(name(i) for i in ids))
        if duplicate:
            add('repeated_id', count=duplicate, warning='核查配对、重复测量或重复计入')
    if complete:
        ids = [i for i in ids if str(rows[i].get(complete)).strip().lower() in ('true','1','yes','是')]
        if len(ids)!=len(rows):
            add('denominator', column=complete, included=len(ids), total=len(rows),
                excluded=[name(i) for i,r in enumerate(rows) if str(r.get(complete)).strip().lower() not in ('true','1','yes','是')][:MAX_CASES])
    if 'split' in fields:
        counts = Counter(str(r.get('split')) for r in rows)
        if len(counts)>1:
            add('split_boundary', counts=dict(counts.most_common(12)), warning='检查校准、训练与测试是否混用，标签共存本身不证明泄漏')
    def pairs(a,b):
        for i in ids:
            x,y = number(rows[i].get(a)),number(rows[i].get(b))
            if x is not None and y is not None:
                yield i,x,y
    if ref and pred:
        triple = list(pairs(ref,pred))
        values = set(cutoffs)
        if not values and 'threshold' in fields:
            values={n for r in rows if (n:=number(r.get('threshold'))) is not None}
        if len(values)>24:
            raise ValueError('阈值过多，限定预先规定的比较')
        if triple:
            i,x,y=max(triple,key=lambda a:abs(a[2]-a[1]))
            add('largest_gap', columns=[ref,pred], case=name(i), reference=x, prediction=y, n=len(triple),
                excluded_or_missing=len(rows)-len(triple))
        series=[]
        for t in sorted(values):
            above=[i for i,x,y in triple if x<t<=y]
            below=[i for i,x,y in triple if y<t<=x]
            series.append((t,set(above),set(below)))
            add('direction_at_cutoff', columns=[ref,pred], cutoff=t,n=len(triple),
                agreement=len(triple)-len(above)-len(below), over_count=len(above),under_count=len(below),
                over=[name(i) for i in above[:MAX_CASES]],under=[name(i) for i in below[:MAX_CASES]],
                reference_below=sum(x<t for _,x,y in triple),predicted_above_or_equal=sum(y>=t for _,x,y in triple))
            if alternative_ref and ref!=alternative_ref:
                flips=[name(i) for i,x,y in triple if (z:=number(rows[i].get(alternative_ref))) is not None and (x>=t)!=(z>=t)]
                if flips:
                    add('reference_sensitive', cutoff=t, cases=flips[:MAX_CASES], count=len(flips))
        if len(series)>1:
            for j,direction in [(1,'over'),(2,'under')]:
                same=set.intersection(*(a[j] for a in series))
                if same:
                    add('persistent_direction', direction=direction, n=len(triple), count=len(same),
                        cases=[name(i) for i in sorted(same)[:MAX_CASES]],
                        thresholds=[a[0] for a in series], agreements=[len(triple)-len(a[1])-len(a[2]) for a in series])
    if base and new:
        d=[(i,b-a) for i,a,b in pairs(base,new)]
        if d:
            total=math.fsum(v for _,v in d)
            extreme=max(d,key=lambda a:abs(a[1]))
            add('paired_change',columns=[base,new],n=len(d),missing=len(ids)-len(d),
                positive=sum(v>0 for _,v in d),negative=sum(v<0 for _,v in d),
                mean=total/len(d),median=statistics.median(v for _,v in d),
                largest_case=name(extreme[0]),mean_without_largest=(total-extreme[1])/(len(d)-1) if len(d)>1 else None)
            if group:
                groups=defaultdict(list)
                for i,v in d:
                    groups[str(rows[i].get(group))].append(v)
                if 1<len(groups)<=32:
                    for g,vals in groups.items():
                        subtotal=math.fsum(vals)
                        add('group_contrast',column=group,group=g[:100],n=len(vals),total_n=len(d),
                            group_mean=subtotal/len(vals),group_sum=subtotal,net_sum=total,
                            mean_without_group=(total-subtotal)/(len(d)-len(vals)),
                            sign_reversal=subtotal*total<0)
    for field in sorted(fields & {'violation','failed','error_flag','event','违规'}):
        counts=Counter(str(r.get(field)) for r in rows)
        add('event_counts',column=field,n=len(rows),counts=dict(counts.most_common(10)))
    return events


def scan(path,cutoffs=(),mapping=None):
    path=Path(path)
    items=[]
    try:
        for label,rows in tables(path):
            findings=screen(rows,cutoffs,mapping)
            items.append(dict(table=label,rows=len(rows),findings=findings,
                              disposition='exploratory' if findings else 'manual_review'))
            if len(items)>=64:
                raise ValueError("超过自动子表上限，须审查其余结果")
        if not items:
            items.append(dict(disposition='manual_review',reason='未识别行表，回读原始指标/图像/文本'))
    except (ValueError,TypeError,UnicodeError,csv.Error,RecursionError,OverflowError) as exc:
        items.append(dict(disposition='manual_review',reason=str(exc)[:200]))
    return items
