/** Shared format names, without loading workflow schemas. */
import type { ProjectFormat } from "./enums.ts";
export type { ProjectFormat } from "./enums.ts";


export const FORMAT_LABELS: Record<ProjectFormat, string> = {
  manju: "漫剧",
  duanju: "短剧",
  short_novel: "短篇网文",
  male_long: "男频中长篇",
  female_long: "女频中长篇",
  ip_adapt: "IP 改编",
};
