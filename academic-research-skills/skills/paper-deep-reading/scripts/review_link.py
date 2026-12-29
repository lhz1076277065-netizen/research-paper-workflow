"""Read-only linkage of independent host reports to a delivery. Never issue panel tickets."""
import hashlib, json, re
from pathlib import Path
import assurance48, panel, research47, phase_control as P, professional_flow as F


def require(ok, reason):
    if not ok:
        raise ValueError('追加审查凭据不完整 ' + reason)


def ref(name, expected):
    p = Path(name)
    require(p.is_file() and not p.is_symlink(), str(p))
    item = F.ref(p)
    require(item['sha256'] == expected, '原件指纹变化 ' + p.name)
    return item


def log(path):
    """Read only the relevant local events. Never export log contents."""
    p = Path(path)
    require(p.is_file() and not p.is_symlink() and p.suffix == '.jsonl', '缺会话日志')
    with p.open('rb') as stream:
        for raw in stream:
            if not any(key in raw for key in (b'session_meta', b'function_call', b'custom_tool_call', b'task_complete', b'task_started', b'turn_aborted')):
                continue
            event = json.loads(raw)
            data = event.get('payload', {})
            if event['type'] == 'session_meta':
                yield 'meta', data
            elif event['type'] in ('response_item', 'event_msg'):
                yield data.get('type'), data


def dispatch(path, parent):
    tasks = {}
    owner = None
    for kind, row in log(path):
        if kind == 'meta':
            require(owner is None and row['id'] == parent, '原会话不符')
            owner = parent
        if kind == 'function_call' and row.get('name') == 'spawn_agent':
            args = json.loads(row['arguments'])
            task = '/root/' + args['task_name']
            tasks.setdefault(task, []).append((row['call_id'], args.get('fork_turns')))
    require(owner, '缺主会话')
    return tasks


def observe(seat, parent, tasks, original, word, archive, changed):
    path = None
    seen = set()
    complete = False
    for kind, row in log(seat['log']):
        if kind == 'meta':
            src = row['source']['subagent']['thread_spawn']
            require(path is None and row['id'] == seat['agent'] and
                    src['parent_thread_id'] == parent, '独立席位来源不符')
            path = src['agent_path']
        elif kind in ('task_started', 'turn_aborted', 'task_complete'):
            complete = kind == 'task_complete'
        elif kind in ('function_call_output', 'custom_tool_call_output'):
            output = str(row.get('output', ''))
            seen.update(h for h in (original, word, archive) if h in output)
    selected = [call for call, fork in tasks.get(path, []) if fork == 'none']
    require(path and len(selected) == len(tasks.get(path, [])) == 1, '无唯一隔离派发 ' + str(path))
    require(complete and original in seen, '缺实读指纹或终态 ' + path)
    if changed:
        require({word, archive} <= seen, '缺原席核对改后稿包 ' + path)
    return path, selected[0]


def decisions(text):
    def verdict(field):
        labels = re.findall('(?:' + field + r')[^\w]{0,12}(PASS|BLOCKED|FAIL|REVISE|REJECT|HOLD|MAJOR|MINOR)\b', text, re.I)
        values = {s.upper() for s in labels}
        require(len(values) == 1, '缺少唯一判决 ' + field)
        return values.pop()
    return verdict('science|科学(?:判决|结论)?'), verdict('submission|投稿(?:判决|资格)?|资格判决')


def check(s, delivery):
    project = s['project_id']
    require(project and delivery['project_id'] == project, '跨项目')
    require(any(P.load(p)['id'] == project for p in delivery['phases']), '主阶段不符')
    word, archive = s['word_sha'], s['zip_sha']
    for key, h in [('paper', word), ('archive', archive)]:
        ref(s[key], h)
        ref(delivery[key], h)
    package = assurance48.inventory(s['archive'], word)
    seats = s['seats']
    require(set(seats) == set(panel.SEATS), '须提供各独立席')
    require(s['parent'] and s['parent'] not in {r['agent'] for r in seats.values()}, '会话身份重复')
    tasks = dispatch(s['parent_log'], s['parent'])
    seen, copies, reports = set(), {}, {}
    source = Path(s['source'])
    before = panel.manifest(source)
    original = before['paper.docx']
    require(s['snapshot_sha'] == fingerprint(before), '送审快照变化')
    current = Path(s['current'])
    require(not any(p.is_symlink() for p in current.rglob('*')), '主张材料包含软链接')
    files = panel.manifest(current)
    require(files['paper.docx'] == word, '主张核验版本不符')
    consistency = ref(s['consistency'], s['consistency_sha'])
    criteria = P.load(consistency['path'])
    kind = P.load(source/'venue.json').get('study_kind', 'quantitative')
    checked = research47.consistency(current, criteria, files, kind)
    changed = original != word or bool(s.get('previous_archive'))
    if s.get('previous_archive'):
        ref(s['previous_archive'], s['previous_sha'])
        assurance48.inventory(s['previous_archive'], original)
    for role, item in seats.items():
        folder = Path(item['paper']).parent
        require(Path(item['paper']).name == 'paper.docx', '缺席位稿件')
        if folder not in copies:
            require(not any(p.is_symlink() for p in folder.rglob('*')), '快照包含软链接')
            copies[folder] = panel.manifest(folder)
        require(copies[folder] == before, '六席输入快照不一致 ' + role)
        path, call = observe(item, s['parent'], tasks, original, word, archive, changed)
        require(Path(item['report']).parent.name == role, '报告席位不一致')
        report = ref(item['report'], item['hash'])
        body = Path(item['report']).read_text()
        require(original in body, '报告未绑定原稿 ' + role)
        follow = None
        if changed:
            require(Path(item['addendum']).parent.name == role, '复核席位不一致')
            follow = ref(item['addendum'], item['addendum_sha'])
            body = Path(item['addendum']).read_text()
            require(word in body and archive in body, '复核未绑定实际稿包 ' + role)
        science, submission = decisions(body)
        keys = [item['agent'], path, call, item['hash']]
        if follow:
            keys.append(item['addendum_sha'])
        require(all(keys) and len(set(keys)) == len(keys) and not seen.intersection(keys), '重复席位或报告')
        seen.update(keys)
        reports[role] = dict(agent=item['agent'], task=path, call=call, report=report, followup=follow,
                             science=science, submission=submission)
    return dict(project_id=project, word=word, archive=archive, members=len(package['files']),
                original=original, snapshot=s['snapshot_sha'], consistency=checked, seats=reports,
                science_passed=sum(v['science']=='PASS' for v in reports.values()),
                submission_pending=[k for k,v in reports.items() if v['submission']!='PASS'],
                scope='supplemental_author_review', native_ticket=False, publication_authorized=False)


def fingerprint(files):
    return hashlib.sha256(json.dumps(files, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def linked(spec):
    record = spec['review_link']
    path = ref(record['path'], record['sha256'])['path']
    result = check(P.load(path), spec)
    result['receipt'] = record
    return result


def historical_index(review, link):
    """Follow the original report and line to the current seat, never infer issue closure."""
    records, texts, mapping = {}, {}, {}
    for rnd in review['rounds']:
        for role, seat in rnd['seats'].items():
            h = seat['report_sha']
            original = ref(seat['report'], h)
            records[(role,h)] = (rnd['index'], original)
            texts[h] = Path(original['path']).read_text().splitlines()
    for item in review['issues']:
        key, role, h, line = item['id'], item['role'], item['report_sha'], item['line']
        number, origin = records[(role,h)]
        require(key not in mapping and 1 <= line <= len(texts[h]) and
                texts[h][line-1] == item['issue'], '历史意见与原件行不符')
        current = link['seats'][role]
        mapping[key] = dict(round=number, original=origin, line=line, role=role,
                            original_status=item['status'], current_agent=current['agent'],
                            current_report=current['report'], followup=current['followup'])
    return dict(reports=len(records), items=mapping, scope='role_correspondence_only',
                closes_original_issues=False)
