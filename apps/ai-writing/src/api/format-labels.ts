import { FORMAT_LABELS, type ProjectFormat } from "@xiezuomanju/domain/formats";

/** The editor uses a shorter label for short novels; all other names are shared. */
export function formatLabel(format: ProjectFormat) {
  return format === "short_novel" ? "短篇" : FORMAT_LABELS[format];
}
