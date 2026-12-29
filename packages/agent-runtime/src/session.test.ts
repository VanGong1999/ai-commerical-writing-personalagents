import {appendFileSync, mkdtempSync, rmSync} from "node:fs";
import {join} from "node:path";
import {tmpdir} from "node:os";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  createJsonlSessionStore,
  inspectCrashBoundary,
  type SessionEvent,
  type SessionEventType,
} from "./session.ts";

function ev(type: SessionEventType, payload?: Record<string, unknown>): SessionEvent {
  return { ts: "2026-01-01T00:00:00.000Z", type, runId: "r1", payload };
}

describe("inspectCrashBoundary", () => {
  it("空日志不存疑", () => {
    assert.equal(inspectCrashBoundary([]).inDoubt, false);
  });

  it("tool_call 后崩溃判 inDoubt 且带 pendingToolCall", () => {
    const r = inspectCrashBoundary([ev("tool_call", { name: "artifact_create", id: "call_1" })]);
    assert.equal(r.inDoubt, true);
    assert.equal(r.lastType, "tool_call");
    assert.deepEqual(r.pendingToolCall, { name: "artifact_create", id: "call_1" });
  });

  it("model_call 后崩溃可安全重试", () => {
    const r = inspectCrashBoundary([ev("model_call")]);
    assert.equal(r.inDoubt, true);
    assert.equal(r.lastType, "model_call");
    assert.match(r.reason ?? "", /可安全重试/);
  });

  it("thinking/reply 与 model_call 同类：仍判 inDoubt、走续跑门禁", () => {
    for (const t of ["thinking", "reply"] as const) {
      const r = inspectCrashBoundary([ev(t)]);
      assert.equal(r.inDoubt, true, `${t} 应判 inDoubt`);
      assert.equal(r.lastType, t);
      assert.match(r.reason ?? "", /可安全重试/);
    }
  });

  it("run_end/receipt 后不存疑", () => {
    assert.equal(inspectCrashBoundary([ev("run_end")]).inDoubt, false);
    assert.equal(inspectCrashBoundary([ev("receipt")]).inDoubt, false);
  });
});

describe("JSONL restart", () => {
  for (const partial of [true,false]) {
    it(`keeps the first resumed tool event after a ${partial ? "torn" : "complete"} final line without LF`, t => {
      const dir = mkdtempSync(join(tmpdir(),"session-restart-"));
      t.after(()=>rmSync(dir,{recursive:true,force:true}));
      const path = join(dir,"events.jsonl");
      const initial = createJsonlSessionStore(path);
      initial.append(ev("run_start"));
      const reply = Buffer.from(JSON.stringify(ev("reply",{text:"最后一段🌧"})));
      appendFileSync(path,partial ? reply.subarray(0,reply.indexOf("🌧")+2) : reply);
      const reopened = createJsonlSessionStore(path);
      reopened.append(ev("tool_call",{id:"actual",name:"artifact_update"}));
      const events = reopened.readAll();
      assert.deepEqual(events.map(e=>e.type),partial ? ["run_start","tool_call"] : ["run_start","reply","tool_call"]);
      assert.equal(inspectCrashBoundary(events).inDoubt,true);
    });
  }

  it("restores only the server-confirmed private snapshot even with a later orphan and multi-block Unicode", t=>{
    const dir = mkdtempSync(join(tmpdir(),"session-private-"));
    t.after(()=>rmSync(dir,{recursive:true,force:true}));
    const store = createJsonlSessionStore(join(dir,"events.jsonl"));
    const value = "线索🌧".repeat(23000);
    store.append(ev("run_start"));
    for (const ref of ["old","acknowledged","orphan"]) store.append(ev("private_working_context",{ref,value}));
    store.append(ev("heartbeat"));
    const restarted = createJsonlSessionStore(store.path);
    assert.deepEqual(restarted.readAll().map(e=>e.type),["run_start","heartbeat"]);
    const selected = restarted.readAll({privateWorkingContext:true, workingContextRef:"acknowledged"});
    assert.deepEqual(selected,[ev("private_working_context",{ref:"acknowledged",value})]);
    assert.deepEqual(restarted.readAll({privateWorkingContext:true, workingContextRef:"missing"}),[]);
  });
});
