import type { JobEvent } from "./sse";

export function isJobReplayReset(event: JobEvent): boolean {
  return event.type === "replay_gap" && event.reset === true;
}

/** Rendered job output is replaced when the server changes to its durable snapshot. */
export function appendJobText(
  previous: string,
  event: JobEvent,
  options: {separator?: string; maxChars?: number; includeMessage?: boolean} = {},
): string {
  if (isJobReplayReset(event)) return "";
  const text = (typeof event.token === "string" && event.token) ||
    (typeof event.text === "string" && event.text) ||
    (options.includeMessage && typeof event.message === "string" && event.message) || "";
  if (!text) return previous;
  const result = previous + (previous ? options.separator || "" : "") + text;
  return options.maxChars ? result.slice(-options.maxChars) : result;
}
