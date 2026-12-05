"""Versioned, UTF-8-budgeted views of existing memory; never writes or repairs it."""
import hashlib
import json
import re

MAX_READ_BYTES = 8192


def _size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8'))


def _budget(value):
    return min(MAX_READ_BYTES, max(1024, int(value or MAX_READ_BYTES)))


def _metadata(row, expected_hash=None):
    content = row.content or ''
    version = hashlib.sha256(content.encode('utf-8')).hexdigest()
    if expected_hash is not None and version != expected_hash:
        raise ValueError('memory_version_changed')
    return {'path':row.path, 'hash':row.hash, 'contentHash':version,
            'writeHashVerified':row.hash == version, 'offsetUnit':'unicode_codepoint',
            'isHypothesis':row.is_hypothesis, 'confidence':row.confidence,
            'sourceRunId':row.source_run_id, 'sourceConversationId':row.source_conversation_id,
            'frozen':row.frozen, 'updatedAt':row.updated_at.isoformat() if row.updated_at else None}


def _fit_text(text, begin, end, build, max_bytes):
    """Find the largest complete-codepoint prefix whose *entire JSON* fits."""
    if _size(build(begin)) > max_bytes:
        raise ValueError('read_metadata_exceeds_budget')
    low, high = begin, end
    while low < high:
        middle = (low + high + 1) // 2
        if _size(build(middle)) <= max_bytes:
            low = middle
        else:
            high = middle - 1
    if low == begin and end > begin:
        raise ValueError('read_budget_too_small')
    return build(low)


def memory_text_page(row, *, char_offset=None, offset=0, limit=None, query=None,
                     max_chars=12000, max_bytes=MAX_READ_BYTES, expected_hash=None):
    meta = _metadata(row, expected_hash)
    content = row.content or ''
    lines = content.splitlines(keepends=True)
    start_line = max(0, int(offset or 0))
    begin = min(len(content), max(0, int(char_offset))) if char_offset is not None else sum(map(len, lines[:start_line]))
    begin = min(begin, len(content))
    match = re.search(re.escape(query), content[begin:], re.IGNORECASE) if query else None
    search_start = begin
    if query:
        if not match:
            result = {**meta,'content':'','totalChars':len(content),'charOffset':begin,'endCharOffset':begin,
                    'nextCharOffset':None,'truncated':False,'matched':False,'query':query,
                    'searchedStartCharOffset':begin,'searchedEndCharOffset':len(content)}
            if _size(result) > _budget(max_bytes):
                raise ValueError('read_metadata_exceeds_budget')
            return result
        match_offset = begin + match.start()
        begin = max(search_start, match_offset - 80)
        meta.update(matched=True, query=query, matchCharOffset=match_offset,
                    nextSearchCharOffset=search_start + match.end())
    line_end = len(content)
    if limit is not None and char_offset is None and not query:
        line_end = sum(map(len, lines[:start_line + max(1, int(limit))]))
    end = min(len(content), line_end, begin + min(12000, max(1, int(max_chars))))
    def build(stop):
        return {**meta,'content':content[begin:stop],'totalChars':len(content),
                'charOffset':begin,'endCharOffset':stop,'nextCharOffset':stop if stop < len(content) else None,
                'lineOffset':len(re.findall(r'\r\n|\r|\n',content[:begin])),
                'truncated':stop < len(content),'readComplete':begin == 0 and stop == len(content)}
    return _fit_text(content, begin, max(begin, end), build, _budget(max_bytes))


def _episode(value):
    if isinstance(value, bool):
        return 0
    try:
        return max(0, int(value))
    except (ValueError, TypeError):
        digits = re.sub(r'\D', '', str(value or ''))
        return int(digits) if digits else 0


def ledger_page(row, *, query=None, entry_id=None, entry_index=None, status=None, overdue_only=False,
                current_ep=None, entry_offset=0, limit=20, text_offset=None, text_limit=2000,
                max_bytes=MAX_READ_BYTES, expected_hash=None):
    meta = _metadata(row, expected_hash)
    try:
        ledger = json.loads(row.content or '')
    except (TypeError, ValueError) as error:
        raise ValueError('invalid_ledger') from error
    entries = ledger.get('entries') if isinstance(ledger, dict) else None
    if not isinstance(entries, list) or any(not isinstance(e, dict) or not isinstance(e.get('id'),str)
            or not isinstance(e.get('text',''),str) for e in entries):
        raise ValueError('invalid_ledger_entries')
    current = _episode(current_ep)
    is_open = lambda e: (e.get('status') or 'open') == 'open'
    is_overdue = lambda e: is_open(e) and current > 0 and _episode(e.get('dueEp')) > 0 and current > _episode(e.get('dueEp'))
    opened = sum(is_open(e) for e in entries)
    overdue_count = sum(is_overdue(e) for e in entries) if current else (None if opened else 0)
    if overdue_only and not current:
        raise ValueError('current_episode_required')
    matches = []
    pattern = re.compile(re.escape(query),re.IGNORECASE) if query else None
    for index, entry in enumerate(entries):
        if entry_id is not None and entry['id'] != entry_id or entry_index is not None and index != entry_index:
            continue
        if status and (entry.get('status') or 'open') != status or overdue_only and not is_overdue(entry):
            continue
        if pattern and not pattern.search(entry['id']) and not pattern.search(entry.get('text','')):
            continue
        matches.append((index, entry))
    if text_offset is not None and len(matches) != 1:
        raise ValueError('one_entry_required_for_text_cursor')
    start = max(0,int(entry_offset or 0))
    page_limit = min(40,max(1,int(limit or 20)))
    base = {**meta,'totalEntries':len(entries),'matchedEntries':len(matches),'entryOffset':start,
            'entryOffsetUnit':'filtered_entry_index','totalOpen':opened,'openEntries':opened,
            'paid':sum(e.get('status') == 'paid' for e in entries),'overdueCount':overdue_count,
            'healthy':overdue_count == 0 if overdue_count is not None else None,
            'beforeExtendOk':overdue_count == 0 if overdue_count is not None else None,
            'overdueIdsScope':'returned_page','query':query,'currentEp':current or None,
            'entries':[],'overdue':[],'returnedCount':0,'nextEntryOffset':None,'truncated':False}
    budget = _budget(max_bytes)
    if _size(base) > budget:
        raise ValueError('read_metadata_exceeds_budget')
    returned = []
    for index, entry in matches[start:start + page_limit]:
        text = entry.get('text','')
        text_begin = min(len(text),max(0,int(text_offset))) if text_offset is not None else 0
        if text_offset is None and pattern:
            hit = pattern.search(text)
            if hit:
                text_begin = max(0,hit.start() - 80)
        maximum = min(len(text),text_begin + min(4000,max(1,int(text_limit or 2000))))
        identity = {'entryIndex':index}
        if len(entry['id'].encode()) <= 256:
            identity['id'] = entry['id']
        else:
            identity.update(idPreview=entry['id'][:64],idTruncated=True)
        for field in ('plantEp','dueEp','payoffEp'):
            if field in entry:
                identity[field] = _episode(entry[field])
        identity['status'] = str(entry.get('status') or 'open')[:128]
        def build(stop):
            result = {**identity,'text':text[text_begin:stop], 'textCharOffset':text_begin,
                      'endTextCharOffset':stop,'nextTextCharOffset':stop if stop < len(text) else None,
                      'totalTextChars':len(text),'textTruncated':text_begin > 0 or stop < len(text)}
            items = returned + [result]
            position = start + len(items)
            overdue_ids = [item.get('id',{'entryIndex':item['entryIndex']}) for item in items
                           if is_overdue(entries[item['entryIndex']])]
            return {**base,'entries':items,'overdue':overdue_ids,'returnedCount':len(items),
                    'nextEntryOffset':position if position < len(matches) else None,
                    'truncated':position < len(matches) or any(item['textTruncated'] for item in items)}
        if returned and _size(build(maximum)) > budget:
            break
        packed = _fit_text(text,text_begin,maximum,build,budget)
        returned = packed['entries']
    if not returned:
        return base
    position = start + len(returned)
    return {**base,'entries':returned,'overdue':[item.get('id',{'entryIndex':item['entryIndex']}) for item in returned
            if is_overdue(entries[item['entryIndex']])], 'returnedCount':len(returned),
            'nextEntryOffset':position if position < len(matches) else None,
            'truncated':position < len(matches) or any(item['textTruncated'] for item in returned)}
