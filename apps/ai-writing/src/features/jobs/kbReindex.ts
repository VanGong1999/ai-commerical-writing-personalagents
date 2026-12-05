export function reindexSummary(value: string | null | undefined): string | null {
  if (!value) return null;
  try {
    const data = JSON.parse(value);
    if (!data || typeof data !== 'object' || Array.isArray(data)) return null;
    const { total, reindexed } = data;
    const failed = data.failed ?? 0, revoked = data.revoked ?? 0, cached = data.cached ?? 0;
    const pending = data.pending ?? total - reindexed - failed - revoked;
    if (![total, reindexed, failed, revoked, pending, cached].every(n => Number.isSafeInteger(n) && n >= 0)
        || reindexed + failed + revoked + pending !== total || cached > reindexed) return null;
    return `已更新 ${reindexed}/${total} 篇${cached ? `，复用 ${cached} 篇` : ''}${failed || revoked || pending ? `；失败 ${failed}，来源失效 ${revoked}，待处理 ${pending}` : ''}`;
  } catch { return null; }
}
