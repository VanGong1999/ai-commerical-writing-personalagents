/** Public Studio entry; each panel/helper has one implementation under ./deliverables/. */
export { SynopsisPanel } from './deliverables/synopsis';
export type { SynopsisParts } from './deliverables/synopsis';
export { restoreOutlineDraft, persistOutlineDraft, OutlineStoredVersion, createOutlineTextDraft, outlineTextUpdates, rebaseOutlineTextRow, saveOutlineTextDraft, OutlineDualView } from './deliverables/outline';
export { MANJU_DELIVERABLES, deliverablesForFormat, deliverableCompletion, bodyTypesFor, bodyTextOf } from './deliverables/catalog';
export type { DeliverableId, DeliverableCompletion } from './deliverables/catalog';
export { MilestoneBar } from './deliverables/milestones';
export type { MilestoneItem } from './deliverables/milestones';
export { PackagePanel } from './deliverables/package';
export { SettingPanel } from './deliverables/setting';
export { CharacterBiblePanel } from './deliverables/characters';
export { EmotionCurvePanel, ForesightPanel, QcGatePanel } from './deliverables/review';
export { ManuscriptStudio } from './deliverables/manuscript';
export { bodyUnitNo } from './pendingUnits';
