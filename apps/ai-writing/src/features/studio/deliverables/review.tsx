/** review: canonical Studio implementation, public exports in ../deliverables.tsx. */
import { type Artifact, type ProjectFormat } from "@xiezuomanju/domain";
import { CoolPointWorkbench, ForesightWorkbench } from "../DeepMethodPanels";
import { DeAiWorkbench } from "../DeAiWorkbench";

export function EmotionCurvePanel({
  values,
  projectId,
  artifacts,
}: {
  values: number[];
  projectId?: string;
  artifacts?: Artifact[];
}) {
  return <CoolPointWorkbench projectId={projectId} emotionValues={values} artifacts={artifacts} />;
}

export function ForesightPanel({ projectId }: { projectId?: string }) {
  return <ForesightWorkbench projectId={projectId} />;
}

export function QcGatePanel({ projectId, format }: { projectId?: string; format?: ProjectFormat }) {
  return <DeAiWorkbench projectId={projectId} format={format} />;
}
