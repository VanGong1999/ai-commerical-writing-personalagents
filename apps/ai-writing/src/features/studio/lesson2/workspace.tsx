/** workspace: canonical Studio implementation, public exports in ../NinesLesson2Panels.tsx. */
import type { Artifact } from "@xiezuomanju/domain";
import { CommercialOutlineWorkbench } from './commercial-outline';
import { DissectParamsWorkbench } from './dissection';
import { CoreHookDetailWorkbench } from './core-hook';
import { UnitSevenStepWorkbench } from './unit-stories';
import { PromptComposeWorkbench } from './prompt-compose';
import { StyleExtractWorkbench } from './style-extract';
import { ChaseWifeWorkbench } from './chase-wife';
import { GenerationPolicyPanel } from './generation-policy';

/* ═══════════════ 聚合：短篇全流程工作区（换元七步见 NinesLesson3Panels） ═══════════════ */

export function ShortNovelLesson2Workspace({
  projectId,
  artifacts,
}: {
  projectId?: string;
  artifacts?: Artifact[];
}) {
  return (
    <div className="stack">
      <CommercialOutlineWorkbench projectId={projectId} />
      <DissectParamsWorkbench projectId={projectId} artifacts={artifacts} />
      {/* 换元七步由 FormatWorkspaces S2_SWAP / ShortNovelLesson3Workspace 挂载，避免与 3.md 循环依赖 */}
      <CoreHookDetailWorkbench projectId={projectId} artifacts={artifacts} />
      <UnitSevenStepWorkbench projectId={projectId} />
      <PromptComposeWorkbench projectId={projectId} />
      <StyleExtractWorkbench projectId={projectId} />
      <ChaseWifeWorkbench projectId={projectId} />
      <GenerationPolicyPanel projectId={projectId} />
    </div>
  );
}
