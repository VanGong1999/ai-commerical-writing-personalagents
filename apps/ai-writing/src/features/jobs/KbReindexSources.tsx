import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Button } from '@xiezuomanju/ui';
import { api } from '../../api/client';

const LABELS: Record<string, string> = { pending: '待处理', indexed: '已更新', failed: '失败', revoked: '来源失效' };
export function KbReindexSources({ jobId, status }: { jobId: string; status: string }) {
  const [offset, setOffset] = useState(0);
  const { data, isPending, error } = useQuery({
    queryKey: ['kb-reindex-sources', jobId, offset, status],
    queryFn: () => api.getKbReindexSources(jobId, offset),
    refetchInterval: ['queued', 'running'].includes(status) ? 3000 : false,
  });
  if (error) return <div role="alert">读取来源记录失败：{error.message}</div>;
  if (isPending || !data) return <div>正在读取来源记录…</div>;
  return <section aria-label="索引来源记录" className="stack">
    <div>本次来源清单共 {data.total} 篇。重试沿用本清单；新资料请在知识库重新更新搜索。</div>
    {data.sources.length ? <table><thead><tr><th>原文</th><th>处理结果</th><th>原因</th></tr></thead><tbody>
      {data.sources.map(source => <tr key={source.docId}><td>{source.title}</td><td>{LABELS[source.status] ?? source.status}</td><td>{source.error ?? '—'}</td></tr>)}
    </tbody></table> : <div>本次没有来源记录。</div>}
    <div className="row">
      <Button size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 100))}>上一页</Button>
      <span>{offset + (data.sources.length ? 1 : 0)}–{offset + data.sources.length} / {data.total}</span>
      <Button size="sm" disabled={data.nextOffset === null} onClick={() => data.nextOffset !== null && setOffset(data.nextOffset)}>下一页</Button>
    </div>
  </section>;
}
