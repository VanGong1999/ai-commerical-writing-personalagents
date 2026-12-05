"""Visible causal source bodies, not database cache claims, justify read reuse."""
import json
from app.personal_read_reuse import reuse_tool_result, verify_visible_references
from app.personal_read_pages import encoded


def page(start=0,end=1200,hash='a'*64,tool='read'):
    body='中😀文\r\n'*1000
    return {'tool':tool,'path':'/memories/projects/p/bible/a.md','content':body[start:end],
            'charOffset':start,'endCharOffset':end,'totalChars':len(body),'offsetUnit':'unicode_codepoint',
            'contentHash':hash, 'offset':1 if tool=='read' else start,
            **({'contentFormat':'raw'} if tool=='read' else {'coverage':'exact_character_page'})}


def exchange(data,identity='first',name=None):
    return [{'role':'assistant','tool_calls':[{'id':identity,'function':{'name':name or data['tool'],'arguments':'{}'}}]},
            {'role':'tool','tool_call_id':identity,'content':encoded(data)}]


def reuse(data,history,args=None,name=None):
    return reuse_tool_result(name or data['tool'],args or {},encoded(data),data,history)[1]


def test_partial_overlap_returns_only_new_unicode_text_and_literal_body_references():
    first=page();current=page(600,1800)
    result=reuse(current,exchange(first))
    assert result.get('sparse') is True and 'content' not in result
    assert result['textSegments']==[{'offset':1200,'endCharOffset':1800,'text':current['content'][600:]}]
    reference=result['reusedRanges'][0]
    assert len(reference['previousBodyHash'])==64
    assert {key:value for key,value in reference.items() if key!='previousBodyHash'}=={'offset':600,'endCharOffset':1200,'previousToolCallId':'first'}
    assert len(encoded(result).encode())<len(encoded(current).encode())<=6000


def test_full_overlap_cross_tool_alias_and_explicit_reread():
    current=page(100,1100,tool='read_memory');history=exchange(page())
    result=reuse(current,history)
    assert result['repeated'] is True and 'content' not in result
    assert result['reusedRanges'][0]['previousToolCallId']=='first'
    assert reuse(current,history,{'reread':True})==current
    assert reuse(page(100,1100,hash='b'*64,tool='read_memory'),history).get('content')


def test_user_text_wrong_tool_or_damaged_json_does_not_prove_visible_source():
    original=page();current=page(200,1200)
    for history in [[{'role':'user','content':encoded(original)}],exchange(original,name='list_projects'),
                    exchange(original)[:1]+[{'role':'tool','tool_call_id':'first','content':encoded(original)[:200]}]]:
        assert reuse(current,history)==current
    corrupted={**original,'content':'错'*1200}
    assert reuse(current,exchange(corrupted))==current


def test_wrapper_causal_identity_is_verified_without_trusting_result_tool_field():
    first=page();history=exchange(first,name='tool_invoke')
    history[0]['tool_calls'][0]['function']['arguments']=encoded({'name':'read','args':{'path':first['path']}})
    assert reuse(page(200,1200),history)['repeated']
    history[0]['tool_calls'][0]['function']['arguments']=encoded({'name':'list_projects','args':{}})
    assert reuse(page(200,1200),history).get('content')


def test_sparse_new_segments_keep_their_real_delivery_call_and_no_reference_chains():
    original=page();second=reuse(page(600,1800),exchange(original))
    history=[*exchange(original),*exchange(second,'second')]
    assert reuse(page(1200,1800),history)['reusedRanges'][0]['previousToolCallId']=='second'
    assert reuse(page(0,600),history)['reusedRanges'][0]['previousToolCallId']=='first'


def test_compacted_source_reference_is_explicitly_unavailable_in_actual_model_view():
    original=page();result=reuse(page(200,1200),exchange(original))
    history=[*exchange(original),*exchange(result,'second')]
    assert verify_visible_references(history)[-1]['content']==encoded(result)
    compacted=verify_visible_references(exchange(result,'second'))
    error=json.loads(compacted[-1]['content'])
    assert error['error']=='read_evidence_compacted' and error['needsReread'] is True
    assert error['complete'] is False and error.get('repeated') is not True
    assert verify_visible_references(compacted)==compacted


def test_sparse_generic_read_json_is_preserved_by_micro_compaction():
    from app.routers.personal_agent import _truncate_tool_bodies
    original=page();sparse=reuse(page(600,2400),exchange(original))
    assert sparse.get('sparse') is True and len(encoded(sparse))>1200
    history=[*exchange(original),*exchange(sparse,'second')]
    assert _truncate_tool_bodies(history)[-1]['content']==encoded(sparse)


def test_reused_call_id_from_another_tool_requires_an_exact_body_reference():
    old=page();history=[*exchange(old),*exchange({'tool':'list_projects','projects':[]},name='list_projects')]
    result=reuse(page(200,1200),history)
    assert result["repeated"] and len(result["reusedRanges"][0]["previousBodyHash"])==64
    assert not json.loads(verify_visible_references(history+exchange(result,"check"))[-1]["content"]).get("needsReread")


def artifact_page(start=0,end=1200,field='bodyMarkdown',version=1):
    original=page(start,end)
    return {'tool':'read_artifact','projectId':'p','conversationId':'c','artifact_id':'a',
            'artifact':{'id':'a','projectId':'p','version':version},'field':field,
            'coverage':'exact_character_page','charOffset':start,'endCharOffset':end,
            'offsetUnit':'unicode_codepoint','contentHash':original['contentHash'],field:original['content']}


def test_artifact_reuse_is_field_and_version_scoped_and_missing_bodies_are_reread():
    first=artifact_page();current=artifact_page(600,1800)
    result=reuse(current,exchange(first))
    assert result.get('sparse') is True and 'bodyMarkdown' not in result
    assert result['textSegments'][0]['offset']==1200
    repeated=reuse(first,exchange(first))
    assert repeated['repeated'] is True
    assert reuse(first,exchange(first),{'reread':True})==first
    assert reuse(artifact_page(field='bodyJson'),exchange(first)).get('bodyJson')
    assert reuse(artifact_page(version=2),exchange(first)).get('bodyMarkdown')
    assert verify_visible_references(exchange(repeated,'repeat'))[-1]['content']!=encoded(repeated)
    assert json.loads(verify_visible_references(exchange(repeated,'repeat'))[-1]['content'])['needsReread']
    assert reuse(first,[])==first


def test_malformed_artifact_field_cannot_seed_a_body_or_crash_history_reuse():
    first=artifact_page()
    malformed={**first,'field':[]}
    assert reuse(first,exchange(malformed))==first
