"""Offline inspection of existing review receipts. No dispatch, writes or network."""
import hashlib
import json
import re
from pathlib import Path

ROLES = ('editor', 'field', 'methods', 'replication', 'citations', 'critic')
MARK = re.compile(r'[【\[]\s*(重大|一般|建议)\s*[】\]]|^核销\s+\S+\s*\|\s*open\s*\|')


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def seat_record(folder, role, snapshot):
    base = folder / ('.receipts-' + role)
    receipt = read(base / 'completed.json')
    report, log = (Path(receipt[k]).resolve() for k in ('report', 'log'))
    check(report.parent == log.parent and report.is_relative_to(base.resolve()), 'receipt_path')
    check(digest(report) == receipt['digest'] and digest(log) == receipt['log_sha'], 'receipt_changed')
    check(digest(report.with_name('request.txt')) == receipt['prompt'], 'request_changed')
    check(digest(folder / role / 'input/paper.docx') == snapshot['paper.docx'], 'review_copy_changed')
    started, terminal = [], None
    with log.open() as f:
        for line in f:
            if not line.strip().startswith('{'):
                continue
            item = json.loads(line)
            if item.get('type') == 'thread.started':
                started.append(item.get('thread_id'))
            if item.get('type') in ('turn.completed', 'turn.failed'):
                terminal = item['type']
    check(started == [receipt['thread']] and receipt['thread'] and terminal == 'turn.completed', 'session_unverified')
    lines = report.read_text().strip().splitlines()
    verdict = lines[0].strip('*# ').upper() if lines else ''
    check(verdict in ('PASS', 'REVISE', 'BLOCKED'), 'unknown_verdict')
    flags = [dict(line=i, text=s.strip()) for i, s in enumerate(lines, 1) if MARK.search(s.strip())]
    return dict(thread=receipt['thread'], verdict=verdict, report=str(report),
                digest=receipt['digest'], findings=flags)


def inspect_round(path):
    path = Path(path).resolve()
    snapshot = read(path / 'snapshot.json')
    targeted = (path / 'assignments.json').is_file()
    expected = list(read(path / 'assignments.json')) if targeted else list(ROLES)
    check(expected and set(expected) <= set(ROLES), 'unknown_roles')
    seats, errors, missing = {}, {}, []
    for role in expected:
        if not (path / ('.receipts-' + role) / 'completed.json').is_file():
            missing.append(role)
            continue
        try:
            seats[role] = seat_record(path, role, snapshot)
        except (ValueError, TypeError, KeyError, OSError, AttributeError) as error:
            errors[role] = str(error)
    sealed = (path / 'frozen.json').is_file()
    if sealed:
        seal = read(path / 'frozen.json')
        if (seal.get('inputs') != digest(path / 'snapshot.json') or
                seal.get('first_round') is not (not targeted) or
                set(seal.get('seats', {})) != set(expected) or
                any(any(seal['seats'][k].get(f) != seat[f] for f in ('thread', 'digest', 'verdict'))
                    for k, seat in seats.items())):
            errors['seal'] = 'inconsistent_seal'
    stat = (path / 'snapshot.json').stat()
    return dict(folder=str(path), targeted=targeted, word=snapshot['paper.docx'],
                snapshot_time=stat.st_mtime_ns, sealed=sealed, expected=expected,
                seats=seats, missing=missing, errors=errors,
                passed=sum(v['verdict']=='PASS' for v in seats.values()))


def inspect(manifest):
    """Round order is explicit. Never sort by a directory name or modification time."""
    result = {}
    seen = {}
    for key, spec in manifest.items():
        row = result[key] = dict(publication_authorized=False, review_status='unverified',
                                 issues=[], rounds=[])
        try:
            paper = Path(spec['paper']).resolve()
            row.update(paper=str(paper), sha256=digest(paper))
            paths = spec['rounds']
            check(isinstance(paths, list) and paths, 'missing_rounds')
            for p in paths:
                record = inspect_round(p)
                row['rounds'].append(record)
                if record['errors']:
                    row['issues'].append('invalid_receipt')
                for seat in record['seats'].values():
                    tid = seat['thread']
                    if tid in seen:
                        for owner in {key, seen[tid]}:
                            result[owner]['issues'].append('repeated_reviewer')
                            result[owner]['review_status'] = 'unverified'
                    seen[tid] = key
            last = row['rounds'][-1]
            row.update(same_paper=last['word']==row['sha256'],
                       completed=sum(len(p['seats']) for p in row['rounds']),
                       independent_full_rounds=sum(not p['targeted'] and p['sealed'] and not p['missing']
                                                   and not p['errors'] for p in row['rounds']))
            if row['issues']:
                continue
            if not row['same_paper']:
                row['review_status'] = 'changed_after_review'
            elif last['missing'] or not last['sealed']:
                row['review_status'] = 'incomplete'
            elif last['targeted']:
                row['review_status'] = 'targeted_only'
            elif last['passed'] != len(ROLES):
                row['review_status'] = 'revision_required'
            else:
                # Formal clearance still requires issue lineage, full evidence and delivery checks.
                row['review_status'] = 'six_votes_only'
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
            row['issues'].append(str(error))
    return result
