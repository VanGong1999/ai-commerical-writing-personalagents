export function taskCompletionInstruction(agent,retainedRecovery) {
  if (retainedRecovery) return '只沿用作者确认的候选：已有内容合格时直接重新 QA；有实质缺口时修订原 ID。完成当前岗位门禁和 done_check，不另建候选。';
  const needsArtifacts=(agent.doneContract || []).some(c=>c.type==='artifact_count' && c.min>0);
  return needsArtifacts
    ? '按用户原任务与契约的产物类型、数量交付：核对已有候选版本，只为缺失的类型和数量补充候选；调用 gate_run / done_check。字数衰减 fail 时禁止继续入队下一集。'
    : '按用户原任务完成委派或核查。本岗位契约未要求新建候选；只读报告本身可作为交付，不要为通过验收额外创建稿件。运行已登记的 gate_run 门禁和 done_check 后结束；用户另有创作要求时才派写作岗位。';
}

export function contractRepairInstruction(evaluation,round,maxRounds,retainedRecovery) {
  const missingArtifacts=evaluation.failed?.some(c=>String(c.id).startsWith('done.artifact_count.'));
  const instruction=missingArtifacts
    ? retainedRecovery ? '沿用候选的资格尚未满足，请核对作者确认的版本，不要另建稿件。'
      : '按缺失的产物类型和数量补齐交付：已有候选先核对版本，需要补足数量时用 artifact_create 保存新候选；已有合格交付不重复生成。fs_write / memory_write 不计作稿件。'
    : '当前缺口不是产物数量。只处理以上未满足的门禁、指定工具或人工确认；不要为了验收创建稿件。通过后调用 done_check。';
  return `${evaluation.repairHint}\n这是第 ${round}/${maxRounds} 次修复。${instruction}`;
}
