import type { CrawlReport, CrawlerSource } from "../types/crawler.ts";

export type CrawlerApi = {
  listCrawlerSources: () => Promise<CrawlerSource[]>;
  createCrawlerSource: (input: {
    id: string;
    name: string;
    scope?: string;
    interval?: string;
    enabled?: boolean;
    robotsAck?: boolean;
  }) => Promise<CrawlerSource>;
  patchCrawlerSource: (
    id: string,
    patch: Partial<Pick<CrawlerSource, "enabled" | "robotsAck" | "interval">> & {
      cookie?: string;
    },
  ) => Promise<CrawlerSource>;
  deleteCrawlerSource: (id: string) => Promise<{ status: string }>;
  runCrawlerSource: (id: string, cookie?: string) => Promise<CrawlerSource>;
  listCrawlReports: (sourceId?: string) => Promise<CrawlReport[]>;
  getCrawlReport: (id: string) => Promise<CrawlReport>;
};
