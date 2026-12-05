/** API response and input DTOs; no transport or view dependencies. */


export type CrawlerSource = {
  id: string;
  name: string;
  scope: string;
  interval: string;
  enabled: boolean;
  robotsAck: boolean;
  lastRunAt?: string | null;
  status: string;
  needsCookie?: boolean;
  lastError?: string | null;
  lastItemCount?: number;
  hasCookie?: boolean;
};

export type CrawlReport = {
  id: string;
  sourceId: string;
  platform: string;
  boardName: string;
  title: string;
  bodyMarkdown: string;
  bodyJson: {
    stats?: {
      itemCount?: number;
      genres?: { name: string; count: number }[];
      keywords?: { name: string; count: number }[];
      needsCookie?: boolean;
      cookieHint?: string;
      error?: string | null;
    };
    items?: {
      rank: number;
      title: string;
      author?: string;
      genre?: string;
      abstract?: string;
      status?: string;
      url?: string;
      tags?: string[];
    }[];
    advice?: string[];
    hookSeeds?: string[];
  };
  itemCount: number;
  needsCookie: boolean;
  cookieHint: string;
  status: string;
  error?: string | null;
  createdAt: string;
};
