import type {BackupOperation} from '../../api/client';

const reasons:Record<string,string>={artifact_version_conflict:'同一稿件版本已有不同身份的历史，需先核对版本冲突',existing_identity_differs:'现有内容或归属与备份不同',different_content:'现有内容与备份不同',different_scope:'身份属于不同作品或用户',identity_scope_conflict:'身份归属冲突',unique_key_conflict:'编号或名称已被另一条数据占用',historical_reference_now_exists:'原本缺失的历史关联在此库出现，需人工核对',file_differs:'现有原件字节不同'};
const tableNames:Record<string,string>={project:'作品',artifact:'稿件',artifactversion:'历史版本',memoryfile:'智能体记忆',memorystore:'记忆库',scheduledtask:'例程',knowledgedoc:'资料原件',message:'对话',conversation:'会话',managed_source:'资料文件'};
const dependencyNames:Record<string,string>={derived_indexes:'知识搜索索引需在目标知识库重建',credentials:'模型与渠道凭据需单独配置',knowledge_source:'原件需重新绑定',missing_relation:'历史关联缺失',external_source:'外部原件需重绑',missing_source:'原件缺失',directory_mount:'外部目录需重新授权',excluded_credentials:'凭据需单独配置',configuration:'配置依赖'};
export function BackupPreview({operation}:{operation:BackupOperation}){
 const summary=operation.summary,preview=operation.preview??{};
 return <div className="stack" aria-label="恢复预览">
  <strong>恢复预览</strong>
  <p>{summary.scope}</p><div>备份创建时间：{summary.sourceCreatedAt?new Date(summary.sourceCreatedAt).toLocaleString():'未知'}</div>
  <div>作品 {summary.projects??0} · 稿件 {summary.artifacts??0} · 历史版本 {summary.versions??0} · 记忆 {summary.memories??0} · 资料原件 {summary.documents??0}</div>
  {(summary.projectTitles??[]).length>0&&<div>包含作品：{summary.projectTitles!.join('、')}</div>}
  <div>将新增 {preview.insertCount??0} 条记录；保留当前配置差异 {preview.preservedConfiguration??0} 项；同内容记忆沿用当前时间记录 {preview.preservedMetadata??0} 项。</div>
  <p>作者原采纳、否决与版本历史保留；当前签阅重新核验。新增的旧运行、待确认动作和自动例程停用，不会自动继续执行；当前库已有例程保留目标配置。</p>
  <div role={preview.conflictCount?'alert':undefined}>
   {preview.conflictCount?`发现 ${preview.conflictCount} 项冲突，当前不能恢复，现有作品不会被覆盖。`:'未发现内容冲突。'}
   {!!preview.conflicts?.length&&<ul>{preview.conflicts.map((item,index)=><li key={index}>{reasons[item.reason]??'现有数据或归属有冲突'}（{tableNames[item.table]??'关联记录'}）{item.count?`：${item.count} 项`:''}</li>)}</ul>}
   {(preview.conflictCount??0)>50&&<p>仅显示前 50 项冲突。请在干净作品库恢复，或先独立处理冲突。</p>}
  </div>
  {preview.knowledgeIndexRebuildRequired&&<p>原件会恢复；知识搜索索引不随包迁移，恢复后请在知识库明确发起重建。旧索引任务不会自动重放。</p>}
  <div>需要后续核对或重绑的依赖：{preview.dependencyCount??0} 项。
   {!!preview.dependencies?.length&&<ul>{preview.dependencies.map((item,index)=><li key={index}>{dependencyNames[item.kind]??'来源或环境依赖需重新配置'}{item.name?`：${item.name}`:''}</li>)}</ul>}
   {(preview.dependencyCount??0)>50&&<p>仅显示前 50 项依赖，完整依赖清单保留在原备份包中。</p>}
  </div>
 </div>;
}
