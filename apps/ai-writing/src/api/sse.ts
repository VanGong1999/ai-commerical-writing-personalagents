import type { ContextRef } from "./types/references.ts";
/** Job SSE helpers for `/api/v1/jobs/{id}/events`. */

import { apiBase as base } from "./transport.ts";

export type JobEvent = {
  type: string;
  eventId?: string;
  reset?: boolean;
  source?: string;
  status?: string;
  jobId?: string;
  runId?: string;
  message?: string;
  token?: string;
  text?: string;
  [key: string]: unknown;
};

const terminalJobEvent = (event: JobEvent) => event.type === "done" ||
  ["succeeded", "failed", "cancelled", "dead"].includes(event.status || "");

export function jobEventsUrl(jobId: string, afterId?: string): string {
  const path = `${base}/api/v1/jobs/${encodeURIComponent(jobId)}/events`;
  return afterId ? `${path}?after_id=${encodeURIComponent(afterId)}` : path;
}

/** Browser EventSource handles Last-Event-ID on automatic reconnects. */
export function subscribeJobEvents(
  jobId: string,
  handlers: {
    onEvent: (event: JobEvent) => void;
    onError?: (err: Event) => void;
    onDone?: (event: JobEvent) => void;
    afterId?: string;
  },
): () => void {
  const es = new EventSource(jobEventsUrl(jobId, handlers.afterId));
  let lastId = handlers.afterId;
  let closed = false;
  es.onmessage = (msg) => {
    if (closed) return;
    let data: JobEvent;
    try { data = JSON.parse(msg.data) as JobEvent; }
    catch { data = { type: "raw", message: msg.data }; }
    // Synthetic completion inherits the previous native EventSource ID.
    if (msg.lastEventId && msg.lastEventId === lastId && !terminalJobEvent(data)) return;
    if (msg.lastEventId) {
      lastId = msg.lastEventId;
      data = {...data, eventId: msg.lastEventId};
    }
    handlers.onEvent(data);
    if (terminalJobEvent(data)) {
      closed = true;
      handlers.onDone?.(data);
      es.close();
    }
  };
  es.onerror = (err) => { if (!closed) handlers.onError?.(err); };
  return () => { closed = true; es.close(); };
}

type JobFrame = { event: JobEvent; id?: string };

function parseJobFrame(lines: string[], eof = false): JobFrame | null {
  const data: string[] = [];
  let id: string | undefined;
  for (const line of lines) {
    const colon = line.indexOf(":");
    const key = colon < 0 ? line : line.slice(0, colon);
    const raw = colon < 0 ? "" : line.slice(colon + 1);
    const value = raw.startsWith(" ") ? raw.slice(1) : raw;
    if (key === "data") data.push(value);
    if (key === "id" && !value.includes("\0")) id = value;
  }
  if (!data.length) return null;
  const raw = data.join("\n");
  try { return {event: JSON.parse(raw) as JobEvent, id}; }
  catch { return eof ? null : {event:{type:"raw", message:raw}, id}; }
}

/** Decode split UTF-8, LF/CRLF/CR, multiline data, and a complete final EOF frame. */
async function* readJobFrames(body: ReadableStream<Uint8Array>): AsyncGenerator<JobFrame> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let lines: string[] = [];
  try {
    while (true) {
      const {done, value} = await reader.read();
      buffer += done ? decoder.decode() : decoder.decode(value, {stream:true});
      let match: RegExpExecArray | null;
      while ((match = /\r\n|\r|\n/.exec(buffer))) {
        // A CR at the chunk edge may be half of CRLF.
        if (!done && match[0] === "\r" && match.index === buffer.length - 1) break;
        const line = buffer.slice(0, match.index);
        buffer = buffer.slice(match.index + match[0].length);
        if (line) lines.push(line);
        else {
          const frame = parseJobFrame(lines);
          lines = [];
          if (frame) yield frame;
        }
      }
      if (done) {
        if (buffer) lines.push(buffer);
        const final = parseJobFrame(lines, true);
        if (final) yield final;
        return;
      }
    }
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}

function reconnectDelay(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise(resolve => {
    const finish = () => { clearTimeout(timer); signal?.removeEventListener("abort", finish); resolve(); };
    const timer = setTimeout(finish, ms);
    if (signal?.aborted) finish();
    else signal?.addEventListener("abort", finish, {once:true});
  });
}

/** Fetch stream reconnects on unexpected EOF/network failure with an exclusive cursor. */
export async function* streamJobEvents(
  jobId: string,
  signal?: AbortSignal,
  afterId?: string,
): AsyncGenerator<JobEvent, void, undefined> {
  let cursor = afterId;
  for (let attempt = 0; attempt < 8 && !signal?.aborted; attempt++) {
    let response: Response | undefined;
    try {
      response = await fetch(jobEventsUrl(jobId, cursor), {
        headers: {Accept:"text/event-stream", ...(cursor ? {"Last-Event-ID":cursor} : {})}, signal,
      });
    } catch (error) { if (signal?.aborted) return; }
    if (response) {
      if (!response.ok) throw new Error(await response.text() || response.statusText);
      if (!response.body) throw new Error("SSE response has no body");
      try {
        for await (const frame of readJobFrames(response.body)) {
          const event = frame.id ? {...frame.event, eventId:frame.id} : frame.event;
          if (frame.id && frame.id === cursor && !terminalJobEvent(event)) continue;
          if (frame.id) cursor = frame.id;
          yield event;
          if (terminalJobEvent(event)) return;
          if (signal?.aborted) return;
        }
      } catch (error) { if (signal?.aborted) return; }
    }
    if (attempt < 7) await reconnectDelay(Math.min(250 * 2 ** attempt, 8000), signal);
  }
  if (!signal?.aborted) throw new Error("任务事件连接持续中断，请刷新任务状态后重试。");
}

export type ConversationChatEvent = {
  event: string;
  [key: string]: unknown;
};

/**
 * Personal Agent 对话流（POST + SSE）：把 supervisor 的 plan/tool_call/confirm/done
 * 事件逐条 yield 出来。
 */
export async function* streamConversationChat(
  conversationId: string,
  body: {
    message: string;
    clientMessageId?: string;
    projectId?: string;
    mentionBotIds?: string[];
    forceContinue?: boolean;
    contextRefs?: ContextRef[];
  },
  signal?: AbortSignal,
): AsyncGenerator<ConversationChatEvent, void, undefined> {
  const res = await fetch(`${base}/api/v1/conversations/${encodeURIComponent(conversationId)}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify({
      message: body.message,
      clientMessageId: body.clientMessageId,
      projectId: body.projectId,
      mentionBotIds: body.mentionBotIds,
      forceContinue: body.forceContinue,
      contextRefs: body.contextRefs,
    }),
    signal,
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(detail || res.statusText);
  }
  if (!res.body) throw new Error("SSE response has no body");

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let sep: number;
      while ((sep = buffer.indexOf("\n\n")) >= 0) {
        const chunk = buffer.slice(0, sep);
        buffer = buffer.slice(sep + 2);
        const dataLines: string[] = [];
        for (const line of chunk.split("\n")) {
          if (line.startsWith("data:")) dataLines.push(line.slice(5).trimStart());
        }
        if (!dataLines.length) continue;
        let evt: ConversationChatEvent;
        try {
          evt = JSON.parse(dataLines.join("\n")) as ConversationChatEvent;
        } catch {
          evt = { event: "raw", message: dataLines.join("\n") };
        }
        yield evt;
        if (evt.event === "done" || evt.event === "error" || evt.event === "confirm") {
          return;
        }
      }
    }
  } finally {
    reader.releaseLock();
  }
}
