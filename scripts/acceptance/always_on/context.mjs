// Run only against the ephemeral API via run.py. All facts are synthetic.
import assert from "node:assert/strict";
import {readFileSync, writeFileSync} from "node:fs";
import {join} from "node:path";

assert.match(process.env.API_BASE || "", /^http:\/\/127\.0\.0\.1:\d+$/);
assert.equal(process.env.FEISHU_APP_ID, "fixture");
const {api} = await import("../../../services/agent-worker/src/apiClient.js");
const {maybeCompact} = await import("../../../services/agent-worker/src/contextCompaction.js");
const {providerMessages} = await import("../../../services/agent-worker/src/providerMessages.js");
const file = join(process.env.TMPDIR, "working.json");
const goal = "灯塔来信的验收码为 Q71-LAMP。";
const followup = "## Handoff\n用户追加限制为「禁止发稿」。";
const artifact = "art-9542-green";
let messages = [
  {role: "system", content: "你负责核对项目交接信息。仅依据会话中的事实回答。"},
  {role: "user", content: goal},
  {role: "assistant", content: "", tool_calls: [{id: "w1", type: "function",
    function: {name: "artifact_create", arguments: "{}"}}]},
  {role: "tool", tool_call_id: "w1", content: JSON.stringify({ok: true, artifactId: artifact, version: 3})},
  {role: "user", content: followup}
];
const state = {compactions: 0, handoffs: 0};
for (const kind of ["compaction", "handoff"]) {
  for (let i=0; i<12; ++i) {
    messages.push({role:"assistant", content: ("旧版背景资料，港口的雾与灯塔的光交错。" + i).repeat(27)});
  }
  for (let i=0; i<5; ++i) messages.push({role:"assistant",content:"已核对背景资料第"+i+"项。"});
  const result = await maybeCompact({
    api, state, messages, goal: [goal,followup], projectId:"studio-e2e", agentId:"inspiration.expand",
    cfg: {triggerTokens: 1400, keepTailTokens: 120, handoffAfterCompactions: 2}
  });
  const event = result.event;
  console.log(event?.kind, event?.method, event?.before, event?.after);
  assert.equal(event?.kind, kind);
  assert.equal(event.method, "llm", event.fallbackReason);
  assert.ok(event.after < event.before);
  writeFileSync(file, JSON.stringify(result.messages));
  messages = JSON.parse(readFileSync(file,"utf8"));
  for (const text of [goal,followup]) assert.ok(messages.some(m => m.role==="user" && m.content===text));
  assert.ok(messages.some(m => m.compactionEvidence && m.content.includes(artifact)));
}
const prompt = providerMessages(messages);
assert.ok(prompt.every(m => !("compactionEvidence" in m)));
prompt.push({role:"user", content:"仅输出验收码、用户追加的四字限制、已成功创建的产物 ID，用空格分隔。"});
const answer = await api.chat(prompt, {projectId:"studio-e2e",temperature:0,maxTokens:150});
for (const fact of ["Q71-LAMP", "禁止发稿", artifact]) assert.ok(answer.content.includes(fact), fact);
console.log("PASS live recall of goal, user amendment and write receipt across two persisted summaries");
