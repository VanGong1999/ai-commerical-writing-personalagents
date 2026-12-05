"""Bounded versioned views of the personal assistant's existing artifact text."""
import hashlib
import json

from .context_refs import artifact_text
from .memory_read_pages import _fit_text
from .personal_read_pages import BUDGET, integer


def artifact_page(art, args, detail, metadata):
    offset = integer(args, 'offset', 0, 0)
    count = integer(args, 'limit', 4000, 1, 4000)
    expected = args.get('expectedVersion')
    if expected is not None and (type(expected) is not int or expected < 1):
        raise ValueError('expectedVersion 必须为正整数')
    if expected is not None and expected != art.version:
        return {**detail, 'error':'artifact_version_conflict', 'expectedVersion':expected,
                'currentVersion':art.version, 'complete':False, 'needsRebind':True,
                'next':'稿件已改版，丢弃旧位置；用同一artifact_id和query重新定位当前版本。'}
    field = args.get('field', 'bodyMarkdown')
    if field not in ('bodyMarkdown', 'bodyJson'):
        raise ValueError('field 必须为 bodyMarkdown 或 bodyJson')
    query = args.get('query')
    if query is not None and (not isinstance(query,str) or not query.strip() or len(query)>256):
        raise ValueError('query 必须为1至256码点的非空原文短语')
    content = artifact_text(art) if field == 'bodyMarkdown' else json.dumps(art.body_json,ensure_ascii=False)
    begin = min(offset,len(content))
    extra = {}
    if query is not None:
        match = content.find(query,begin)
        extra.update(query=query,matched=match>=0,searchedStartCharOffset=begin)
        if match>=0:
            extra.update(matchCharOffset=match,matchEndCharOffset=match+len(query),
                         nextSearchHint={'project_id':art.project_id,'artifact_id':art.id,'field':field,
                                         'query':query,'offset':match+len(query),'limit':count,'expectedVersion':art.version})
            begin=max(begin,match-80)
        else:
            extra['searchedEndCharOffset']=len(content)
    version_hash=hashlib.sha256(content.encode('utf-8')).hexdigest()
    def fit(start,search_fields):
        end=min(len(content),start+max(count,len(query)+80 if query else 0))
        if search_fields.get('matched') is False:
            end=start
        base={**detail,'artifact':metadata(art),'versionAfter':art.version,'field':field,
              'contentHash':version_hash,'offsetUnit':'unicode_codepoint','coverage':'exact_character_page',
              'offset':start,'charOffset':start,'length':len(content),'totalChars':len(content),**search_fields}
        def build(stop):
            more=stop<len(content) and search_fields.get('matched') is not False
            return {**base,field:content[start:stop],'endCharOffset':stop,
                    'nextOffset':stop if more else None,
                    'nextReadHint':{'project_id':art.project_id,'artifact_id':art.id,'field':field,
                                    'offset':stop,'limit':count,'expectedVersion':art.version} if more else None,
                    'complete':start==0 and stop==len(content) and search_fields.get('matched') is not False}
        return _fit_text(content,start,end,build,BUDGET)
    variants=[(begin,extra)]
    if extra.get('matched') is True:
        # Long escaped queries can spend most of the envelope twice before any
        # body is delivered. Preserve the hit, not redundant copies of its text.
        compact={key:value for key,value in extra.items() if key not in {'query','nextSearchHint'}}
        compact['nextSearchOffset']=extra['matchEndCharOffset']
        variants.extend([(begin,compact),(extra['matchCharOffset'],compact)])
    for start,search_fields in variants:
        try:
            candidate=fit(start,search_fields)
        except ValueError:
            if extra.get('matched') is not True:
                raise
            continue
        if extra.get('matched') is not True or candidate['endCharOffset']>=extra['matchEndCharOffset']:
            return candidate
    raise ValueError('artifact_match_exceeds_read_budget')
