/**
 * 子智能体进程级隔离入口：父进程通过有界 IPC 传入 job/run，兼容旧环境变量，
 * 结果以 JSONL 行写回 stdout（{kind:'event'|'result'|'error'}）。
 */

import { parentAdmission, receiveNestedSpec, writeFrame } from "./nestedProcess.js";

let spec;
try {
  spec = await receiveNestedSpec();
} catch (err) {
  await writeFrame({kind:'error', code:err.code, message:err.message});
  process.stderr.write(`${err.message}\n`);
  process.exit(2);
}

const { job, run } = spec || {};
if (!job?.id || !run?.id) {
  process.stderr.write("NESTED_AGENT_SPEC requires job.id and run.id\n");
  process.exit(2);
}

// 懒加载：校验通过后再引入重依赖（TS 源 / OpenAI / OTel / api client）
const control = parentAdmission();
const { runAgentJob } = await import("./runSession.js");

const publish = (e) => writeFrame({ kind: "event", event: e });

try {
  const result = await runAgentJob({ job, run, publish, ...control });
  await writeFrame({ kind: "result", result });
  process.exit(0);
} catch (err) {
  await writeFrame({ kind: "error", code:err?.code, message: String(err?.message || err) });
  process.exit(1);
}
