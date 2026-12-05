import assert from 'node:assert/strict';
import test from 'node:test';
import { streamJobEvents, subscribeJobEvents } from '../src/api/sse.ts';

test('fetch reconnect uses the last complete event cursor; CRLF/UTF8/EOF frames survive', async t => {
  const calls=[];
  t.mock.method(globalThis,'setTimeout',(fn)=>{queueMicrotask(fn);return 0;});
  t.mock.method(globalThis,'fetch',async(url, init)=>{
    calls.push({url, headers:init.headers});
    if(calls.length===1) {
      const bytes=new TextEncoder().encode('id: 123-1\r\ndata: {"type":"token","text":"第一条"}\r\n\r\nid: 123-2\r\ndata: {"type":"token","text":"末尾"}');
      return new Response(new ReadableStream({start(c){for(let n=0;n<bytes.length;n+=3)c.enqueue(bytes.slice(n,n+3));c.close();}}));
    }
    return new Response('id: 123-2\ndata: {"type":"token","text":"duplicate"}\n\nid: 123-3\ndata: {"type":"done","status":"dead"}\n\n');
  });
  const events=[];
  for await(const event of streamJobEvents('j')) events.push(event);
  assert.deepEqual(events.map(e=>e.eventId), ['123-1','123-2','123-3']);
  assert.deepEqual(events.map(e=>e.text), ['第一条','末尾',undefined]);
  assert.match(calls[1].url,/after_id=123-2/);
  assert.equal(calls[1].headers['Last-Event-ID'],'123-2');
});

test('fetch does not publish an interrupted JSON tail and has bounded EOF retry',async t=>{
  let calls=0;
  t.mock.method(globalThis,'setTimeout',fn=>{queueMicrotask(fn);return 0;});
  t.mock.method(globalThis,'fetch',async()=>{calls++;return new Response('id: 100-1\ndata: {"type":');});
  const events=[];
  await assert.rejects(async()=>{for await(const event of streamJobEvents('j'))events.push(event);},/中断|断开|reconnect/i);
  assert.deepEqual(events,[]);
  assert.equal(calls,8);
});

test('EventSource preserves event IDs, ignores duplicate frames, and closes on dead',t=>{
  const instances=[];
  class Source {
    constructor(url){this.url=url;this.closed=false;instances.push(this);}
    close(){this.closed=true;}
  }
  const oldSource=globalThis.EventSource;
  globalThis.EventSource=Source;
  t.after(()=>{if(oldSource===undefined)delete globalThis.EventSource;else globalThis.EventSource=oldSource;});
  const events=[],done=[];
  const stop=subscribeJobEvents('j',{afterId:'100-1',onEvent:e=>events.push(e),onDone:e=>done.push(e)});
  const source=instances[0];
  assert.match(source.url,/after_id=100-1/);
  source.onmessage({data:'{"type":"token","text":"new"}',lastEventId:'100-2'});
  source.onmessage({data:'{"type":"token","text":"duplicate"}',lastEventId:'100-2'});
  source.onmessage({data:'{"type":"status","status":"dead"}',lastEventId:'100-3'});
  assert.deepEqual(events.map(e=>e.eventId),['100-2','100-3']);
  assert.equal(done.length,1);
  assert.equal(source.closed,true);
  stop();
});

test('durable-source reset cursor replaces queue cursor before reconnect', async t => {
  const urls=[];
  t.mock.method(globalThis,'setTimeout',fn=>{queueMicrotask(fn);return 0;});
  t.mock.method(globalThis,'fetch',async url=>{
    urls.push(url);
    if(urls.length===1)return new Response('id: step:start\ndata: {"type":"replay_gap","reset":true,"source":"durable_steps"}\n\n');
    return new Response('id: step:1:receipt\ndata: {"type":"step","id":"receipt"}\n\nid: step:1:receipt\ndata: {"type":"done","status":"succeeded"}\n\n');
  });
  const events=[];
  for await(const event of streamJobEvents('j',undefined,'123-1'))events.push(event);
  assert.equal(events[0].reset,true);
  assert.match(urls[0],/after_id=123-1/);
  assert.match(urls[1],/after_id=step%3Astart/);
  assert.deepEqual(events.map(e=>e.type),['replay_gap','step','done']);
});
