import {createHash} from 'node:crypto';
import type {AgentDef} from './types.js';

/** Rechecking a saved edition cannot satisfy a fresh write or human approval. */
export function revalidationPolicy(agent:AgentDef|undefined) {
 const definitionHash=createHash('sha256').update(JSON.stringify(agent ? {
  id:agent.id,tools:agent.tools,skillPath:agent.skillPath,doneContract:agent.doneContract,
 } : null)).digest('hex');
 let reason='';
 if(!agent)reason='原交付岗位已不可用，请重新选择当前岗位派单。';
 else if(['topic.core_hook_critic','topic.hook_critic'].includes(agent.id))reason='此岗位需要写回评审结果，请使用专用评审流程。';
 else if(!agent.doneContract?.length || agent.doneContract.some(c=>!['artifact_count','gate_pass'].includes(c.type)))
  reason='当前岗位合同包含写入、外部行动或人工确认，请通过原岗位流程重新执行对应条款。';
 else if(!agent.tools.includes('artifact_list') || !agent.tools.includes('gate_run'))reason='当前岗位缺少稿件读取或门禁能力，请重新派单。';
 return {eligible:!reason,reason,definitionHash};
}
