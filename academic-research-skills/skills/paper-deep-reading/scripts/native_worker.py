"""Call reviewed upstream functions with real data when there is no CLI."""
import importlib.util,json,sys,csv,math
from pathlib import Path

def main():
    path,data=map(Path,sys.argv[1:3])
    spec=importlib.util.spec_from_file_location('upstream',path)
    module=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=module
    spec.loader.exec_module(module)
    if path.name=='postprocess.py':
        papers=json.loads(data.read_text())
        result=module.dedup({'manuscript':papers})
        print(json.dumps(dict(input_records=len(papers),unique=len(result),papers=result),ensure_ascii=False))
    elif path.name=='randomization.py':
        spec=json.loads(data.read_text())
        if set(spec)!={'arms','n','seed'} or not 2<=spec['n']<=100000:raise ValueError('Expected n, arms, seed')
        result=module.simple_randomization(**spec)
        print(result.to_json(orient='split'))
    elif path.name=='format-checker.py':
        from dataclasses import asdict
        entries=module.load_bibtex_file(str(data))
        if not entries:raise ValueError('No BibTeX entries')
        findings=module.check_consistency(entries)
        for row in entries:
            findings.extend(module.check_entry_structure(row))
            findings.extend(module.check_field_formats(row))
        print(json.dumps(dict(entries=len(entries),findings=[asdict(i) for i in findings]),default=str,ensure_ascii=False))
    elif path.name=='assumption_checks.py':
        names=sys.argv[3:]
        values={k:[] for k in names}
        with data.open(encoding='utf-8-sig',newline='') as stream:
            for row in csv.DictReader(stream,delimiter='\t' if data.suffix.lower()=='.tsv' else ','):
                for k in names:
                    try:x=float(row[k])
                    except (TypeError,ValueError):continue
                    if math.isfinite(x):values[k].append(x)
        result={}
        for k,v in values.items():
            check=module.check_normality(v,plot=False)
            flags=module.detect_outliers(v,plot=False)
            result[k]=dict(n=len(v),normality=check,iqr_outliers=flags['n_outliers'])
        print(json.dumps(result,default=lambda v:v.item(),allow_nan=False))
    else:raise ValueError('Unregistered tool')

if __name__=='__main__':main()
