"""Offline HTTP protocol fault injection; real provider acceptance is separate."""
import json
import httpx
import pytest
from llm_gateway import LLMGateway, GatewaySettings
from llm_gateway import client as module


@pytest.fixture
async def transport(monkeypatch):
    calls=[];response={'data':[{'index':0,'embedding':[.1]*8}]}
    def handle(request):
        calls.append(request)
        return httpx.Response(200,content=json.dumps(response).encode(),headers={'content-type':'application/json'})
    client=httpx.AsyncClient(transport=httpx.MockTransport(handle))
    monkeypatch.setattr(module,'_shared_client',client)
    yield calls,response
    await client.aclose()


@pytest.mark.asyncio
async def test_chat_credentials_never_imply_embedding_capability(transport):
    calls,_=transport
    gateway=LLMGateway(GatewaySettings(minimax_api_key='chat-secret',embedding_base_url='',embedding_api_key=''))
    with pytest.raises(ValueError):await gateway.embed(['source'])
    assert calls==[]


@pytest.mark.asyncio
async def test_empty_embedding_batch_never_sends_http(transport):
    calls,_=transport
    result=await LLMGateway(GatewaySettings(embedding_base_url='https://embed.example/v1',embedding_api_key='separate')).embed([])
    assert result==[] and calls==[]


@pytest.mark.asyncio
@pytest.mark.parametrize('body',[
    {'base_resp':{'status_code':1008,'status_msg':'unsupported'}},
    {'data':[]},
    {'data':[{'index':0,'embedding':[1]*8},{'index':0,'embedding':[2]*8}]},
    {'data':[{'index':1,'embedding':[1]*8}]},
    {'data':[{'index':False,'embedding':[1]*8}]},
    {'data':[{'index':0,'embedding':[True]*8}]},
    {'data':[{'index':0,'embedding':[float('nan')]*8}]},
    {'data':[{'index':0,'embedding':[]}]},
    {'data':[{'index':0,'embedding':['0.1']*8}]},
])
async def test_success_status_does_not_accept_invalid_embedding_envelopes(transport,body):
    _,response=transport;response.clear();response.update(body)
    gateway=LLMGateway(GatewaySettings(embedding_base_url='https://embed.example/v1',embedding_api_key='separate'))
    with pytest.raises(ValueError):await gateway.embed(['source'])


@pytest.mark.asyncio
async def test_all_vectors_have_one_dimension_and_complete_indices(transport):
    _,response=transport;response['data']=[{'index':0,'embedding':[.1]*8},{'index':1,'embedding':[.2]*9}]
    gateway=LLMGateway(GatewaySettings(embedding_base_url='https://embed.example/v1',embedding_api_key='separate'))
    with pytest.raises(ValueError):await gateway.embed(['first','second'])


@pytest.mark.asyncio
async def test_explicit_anonymous_endpoint_never_receives_chat_key(transport):
    calls,_=transport
    result=await LLMGateway(GatewaySettings(minimax_api_key='chat-secret',embedding_base_url='https://embed.example/v1',embedding_api_key='')).embed(['source'])
    assert result==[[.1]*8]
    assert 'authorization' not in calls[0].headers


@pytest.mark.asyncio
@pytest.mark.parametrize('texts',[None,'',{}])
async def test_non_list_empty_input_is_not_a_valid_batch(transport,texts):
    calls,_=transport
    with pytest.raises(ValueError):await LLMGateway(GatewaySettings()).embed(texts)
    assert calls==[]
