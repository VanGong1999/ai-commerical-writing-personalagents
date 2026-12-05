/** package: canonical Studio implementation, public exports in ../deliverables.tsx. */
import { type Artifact, type ProjectFormat } from "@xiezuomanju/domain";
import { PitchSpecWorkbench } from "../DeepMethodPanels";

export function PackagePanel({
  hasHook,
  hasBio,
  outlineCount,
  bodyCount,
  synopsis,
  projectId,
  artifacts,
  projectTitle,
  format = "manju",
}: {
  hasHook: boolean;
  hasBio: boolean;
  outlineCount: number;
  bodyCount: number;
  synopsis?: string;
  projectId?: string;
  artifacts?: Artifact[];
  projectTitle?: string;
  format?: ProjectFormat;
}) {
  return (
    <div className="stack studio-package">
      <PitchSpecWorkbench
        projectId={projectId}
        hasHook={hasHook}
        hasBio={hasBio}
        outlineCount={outlineCount}
        bodyCount={bodyCount}
        synopsis={synopsis}
        format={format}
        artifacts={artifacts}
        projectTitle={projectTitle}
      />
    </div>
  );
}
