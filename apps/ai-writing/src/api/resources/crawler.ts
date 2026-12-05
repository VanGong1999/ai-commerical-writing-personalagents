import type { CrawlerApi } from "../contracts/crawler.ts";
import { http } from "../transport.ts";
import type { CrawlReport, CrawlerSource } from "../types/crawler.ts";

export const crawlerApi: CrawlerApi = {
  listCrawlerSources: () => http<CrawlerSource[]>("/crawler-sources"),
  createCrawlerSource: (input) =>
    http<CrawlerSource>("/crawler-sources", { method: "POST", body: JSON.stringify(input) }),
  patchCrawlerSource: (id, patch) =>
    http<CrawlerSource>(`/crawler-sources/${id}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),
  deleteCrawlerSource: (id) =>
    http<{ status: string }>(`/crawler-sources/${id}`, { method: "DELETE" }),
  runCrawlerSource: (id, cookie) =>
    http<CrawlerSource>(`/crawler-sources/${id}/run`, {
      method: "POST",
      body: JSON.stringify(cookie ? { cookie } : {}),
    }),
  listCrawlReports: (sourceId) =>
    http<CrawlReport[]>(
      sourceId
        ? `/crawler-sources/${encodeURIComponent(sourceId)}/reports`
        : "/crawler-sources/reports/all",
    ),
  getCrawlReport: (id) =>
    http<CrawlReport>(`/crawler-sources/reports/${encodeURIComponent(id)}`),
};
