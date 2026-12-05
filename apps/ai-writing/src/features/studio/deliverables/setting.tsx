/** setting: canonical Studio implementation, public exports in ../deliverables.tsx. */
import { SettingWorkbench } from "../DeepMethodPanels";

export function SettingPanel({ projectId }: { projectId?: string }) {
  return <SettingWorkbench projectId={projectId} />;
}
