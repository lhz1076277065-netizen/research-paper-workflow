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
    materials=folder/role/'input'
    check(not materials.is_symlink() and all(not f.is_symlink() for f in materials.rglob('*')) and
          {str(f.relative_to(materials)):digest(f) for f in materials.rglob('*') if f.is_file()}==snapshot,
          'review_attachments_changed')
    started, terminal, message = [], None, None
    with log.open() as f:
        for line in f:
            if not line.strip().startswith('{'):
                continue
            item = json.loads(line)
            if item.get('type')=='item.completed' and (item.get('item') or {}).get('type')=='agent_message':
                message=item['item'].get('text','').strip()
            if item.get('type') == 'thread.started':
                started.append(item.get('thread_id'))
            if item.get('type') in ('turn.completed', 'turn.failed'):
                terminal = item['type']
    check(started == [receipt['thread']] and receipt['thread'] and terminal == 'turn.completed', 'session_unverified')
    body=report.read_text().strip()
    check(message==body, 'message_mismatch')
    lines = body.splitlines()
    verdict = lines[0].strip('*# ').upper() if lines else ''
    check(verdict in ('PASS', 'REVISE', 'BLOCKED'), 'unknown_verdict')
    flags = [dict(line=i, text=s.strip()) for i, s in enumerate(lines, 1) if MARK.search(s.strip())]
    import review46
    return dict(thread=receipt['thread'], verdict=verdict, report=str(report),
                academic_vote=review46.academic_vote(body,snapshot['paper.docx']),
                conflicting_vote=verdict=='PASS' and review46.conflicting_vote(body,snapshot['paper.docx']),
                digest=receipt['digest'], findings=flags)


def inspect_round(path):
    path = Path(path).resolve()
    snapshot = read(path / 'snapshot.json')
    targeted = (path / 'assignments.json').is_file()
    assignment=read(path/'assignments.json') if targeted else {}
    check(isinstance(assignment,dict),'invalid_assignment')
    expected=list(assignment) if targeted else list(ROLES)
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
        if not targeted:
            import panel
            try:
                panel.check_blind_scope(path,seal)
            except (OSError,ValueError,TypeError,KeyError):
                errors['scope']='invalid_blind_scope'
        if (missing or errors or (targeted and seal.get('assignments_sha256')!=digest(path/'assignments.json')) or
                seal.get('inputs') != digest(path / 'snapshot.json') or
                seal.get('first_round') is not (not targeted) or
                set(seal.get('seats', {})) != set(expected) or
                any(any(seal['seats'][k].get(f) != seat[f] for f in ('thread', 'digest', 'verdict'))
                    for k, seat in seats.items())):
            errors['seal'] = 'inconsistent_seal'
    scope='targeted' if targeted else ('academic' if sealed and seal.get('academic_only') else 'blind')
    if targeted:
        import panel
        if panel.final_scope(assignment,snapshot):
            scope='academic' if panel.academic_scope(assignment) else 'final'
            if sealed and not all(panel.attested(x,snapshot) for x in seats.values()):
                errors['scope']='missing_final_attestation'
    blockers=sum(1 for v in seats.values() for item in v['findings'] if
                 re.search(r'[【\[]\s*(?:重大|一般)\s*[】\]]|^核销\s+\S+\s*\|\s*open',item['text']))
    stat = (path / 'snapshot.json').stat()
    return dict(folder=str(path), targeted=targeted, word=snapshot['paper.docx'],
                snapshot_time=stat.st_mtime_ns, sealed=sealed and not errors, expected=expected,
                review_scope=scope, mandatory_findings=blockers,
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
            check(Path(spec['paper']).is_absolute(),'absolute_paper_required')
            paper = Path(spec['paper']).resolve()
            row.update(paper=str(paper), sha256=digest(paper))
            paths = spec['rounds']
            check(isinstance(paths, list) and paths, 'missing_rounds')
            for p in paths:
                check(Path(p).is_absolute(), 'absolute_round_required')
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
                       independent_full_rounds=sum(p['review_scope']!='targeted' and p['sealed'] and not p['missing']
                                                   and not p['errors'] for p in row['rounds']))
            import continuity47
            row['continuity']=continuity47.history(row['rounds'])
            if row['issues']:
                continue
            if not row['same_paper']:
                row['review_status'] = 'changed_after_review'
            elif last['missing'] or not last['sealed']:
                row['review_status'] = 'incomplete'
            elif last['review_scope']=='targeted':
                row['review_status'] = 'targeted_only'
            elif any(v['conflicting_vote'] for v in last['seats'].values()):
                row['review_status']='conflicting_verdict'
            elif last['review_scope']=='academic':
                row['review_status']='academic_only'
            elif last['passed'] != len(ROLES) or last['mandatory_findings']:
                row['review_status'] = 'revision_required'
            else:
                # Formal clearance still requires issue lineage, full evidence and delivery checks.
                row['review_status'] = 'six_votes_only'
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
            row['issues'].append(str(error))
    # Compute only after cross-project duplicate checks. No inherited votes.
    for row in result.values():
        if row['issues'] or not row.get('same_paper'):
            continue
        last=row['rounds'][-1]
        if last['sealed'] and last['review_scope']!='targeted' and set(last['seats'])==set(ROLES):
            import review46
            votes={role:s['academic_vote'] for role,s in last['seats'].items()}
            row.update(academic_votes=votes,academic_passed=sum(v=='PASS' for v in votes.values()),
                       current_findings=review46.current_findings(last['seats']))
    return result
