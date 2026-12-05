"""Budget final provider payloads, including per-attempt model and output reserve."""
import httpx
import pytest
from llm_gateway import ChatMessage, LLMGateway
from llm_gateway.settings import GatewaySettings
from llm_gateway import client as client_module


def gateway(**kwargs):
    return LLMGateway(GatewaySettings(_env_file=None, llm_context_window_tokens=3000,
        llm_context_output_reserve_tokens=200, llm_context_safety_margin_tokens=100, **kwargs))


def build(gw, **kwargs):
    return gw._build_chat_payload([ChatMessage(role='system', content='规则'), ChatMessage(role='user', content='保留原稿')],
        resolved_model='custom', url='https://example.test/v1', temperature=.2,
        max_tokens=200, tools=None, tool_choice=None, extra_body=None, **kwargs)


def test_tool_schema_alone_can_exhaust_complete_request_budget():
    gw = gateway()
    with pytest.raises(ValueError) as error:
        gw._build_chat_payload([ChatMessage(role='user',content='hi')], resolved_model='custom',
            url='https://example.test/v1',temperature=.2,max_tokens=200,
            tools=[{'type':'function','function':{'name':'large','description':'中文 JSON ' * 1000}}],
            tool_choice='auto',extra_body=None)
    assert getattr(error.value, 'code', '') == 'context_budget_exceeded'
    assert '中文 JSON' not in str(error.value)


def test_extra_body_output_override_is_reserved_before_dispatch():
    with pytest.raises(ValueError) as error:
        gateway()._build_chat_payload([ChatMessage(role='user',content='small')],resolved_model='custom',
            url='https://example.test/v1',temperature=.2,max_tokens=200,tools=None,tool_choice=None,
            extra_body={'max_tokens':3000})
    assert getattr(error.value, 'code', '') == 'context_budget_exceeded'


@pytest.mark.asyncio
async def test_smaller_fallback_is_never_dispatched_when_full_request_does_not_fit(monkeypatch):
    hit=[]
    def handler(request):
        hit.append(request.url.host)
        return httpx.Response(429,json={'error':{'message':'busy'}})
    client=httpx.AsyncClient(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(client_module,'_shared_client',client)
    original=client_module._post_with_retry
    async def once(*args,**kwargs):
        return await original(*args,**kwargs,max_retries=0)
    monkeypatch.setattr(client_module,'_post_with_retry',once)
    try:
        with pytest.raises(ValueError) as error:
            await gateway(llm_model_context_windows={'large':12000,'small':600}).chat(
                [ChatMessage(role='user',content='中文混合 {"revision":42} ' * 100)],
                model='large',base_url='https://primary.test/v1',api_key='key',max_tokens=200,
                fallbacks=[{'model':'small','base_url':'https://backup.test/v1','api_key':'key'}])
        assert getattr(error.value,'code','')=='context_budget_exceeded'
        assert hit==['primary.test']
    finally:
        await client.aclose()


def test_invalid_model_window_configuration_is_rejected():
    with pytest.raises(ValueError):
        GatewaySettings(_env_file=None,llm_model_context_windows={'broken':-1})


@pytest.mark.parametrize('model,url,stream',[
    ('MiniMax-M3.1-Flash','https://example.test/v1',False),
    ('deepseek-flash','https://example.test/v1',False),
    ('custom','http://localhost:11434/v1',False),
    ('custom','https://example.test/v1',True),
])
def test_request_estimate_matches_dispatch_payload_including_provider_fields(model,url,stream):
    from llm_gateway.budget import request_tokens
    gw=LLMGateway(GatewaySettings(_env_file=None,llm_context_window_tokens=20000))
    messages=[ChatMessage(role='user',content='原文😀'),ChatMessage(role='assistant',content='',
        tool_calls=[{'id':'read','type':'function','function':{'name':'read','arguments':'{}'}}]),
        ChatMessage(role='tool',content='正文',tool_call_id='read',name='read')]
    options=dict(resolved_model=model,url=url,temperature=.2,max_tokens=1000,
        tools=[{'type':'function','function':{'name':'read','parameters':{'type':'object'}}}],
        tool_choice='auto',extra_body=None,stream=stream)
    assert gw.estimate_chat_request_tokens(messages,**options)==request_tokens(gw._build_chat_payload(messages,**options))
