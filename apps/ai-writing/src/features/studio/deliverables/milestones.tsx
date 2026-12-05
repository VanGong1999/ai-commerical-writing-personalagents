/** milestones: canonical Studio implementation, public exports in ../deliverables.tsx. */
import { Check, ChevronRight } from "lucide-react";
import type { DeliverableId } from './catalog';

export type MilestoneItem = {
  key: DeliverableId;
  label: string;
  done: boolean;
  detail: string;
};

export function MilestoneBar({
  items,
  active,
  onSelect,
}: {
  items: MilestoneItem[];
  active?: DeliverableId;
  onSelect?: (id: DeliverableId) => void;
}) {
  return (
    <div className="milestone" role="navigation" aria-label="九格交稿里程碑">
      {items.map((i, index) => (
        <div key={i.key} className="milestone__wrap">
          {index > 0 ? (
            <span className="milestone__connector" aria-hidden>
              <ChevronRight size={14} />
            </span>
          ) : null}
          <button
            type="button"
            className="milestone__item"
            data-done={i.done}
            data-active={active === i.key}
            onClick={() => onSelect?.(i.key)}
            aria-current={active === i.key ? "step" : undefined}
          >
            <span className="milestone__index">
              {i.done ? <Check size={13} aria-hidden /> : index + 1}
            </span>
            <span className="milestone__text">
              <strong>{i.label}</strong>
              <span className="muted">{i.detail}</span>
            </span>
          </button>
        </div>
      ))}
    </div>
  );
}
