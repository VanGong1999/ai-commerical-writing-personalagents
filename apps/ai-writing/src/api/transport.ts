/** One base URL, JSON/multipart policy and HTTP error boundary for all clients. */
export const apiBase = (import.meta.env?.VITE_API_BASE as string) || "";

async function request(path: string, init?: RequestInit): Promise<Response> {
  const headers: Record<string, string> = {
    ...(init?.headers as Record<string, string> | undefined),
  };
  const isForm = typeof FormData !== "undefined" && init?.body instanceof FormData;
  if (!isForm && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const res = await fetch(`${apiBase}/api/v1${path}`, {
    ...init,
    headers,
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(detail || res.statusText);
  }
  return res;
}

export async function http<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await request(path, init);
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}





// Browser multipart string fields normalize line endings to CRLF. Percent
// encoding preserves exactly the text held by the editor instead.
export function kbTextBody(content: string): URLSearchParams {
  return new URLSearchParams({ content });
}

/** Binary downloads use the same request/error policy as JSON resources. */
export async function httpDownload(path: string) {
  const response = await request(path);
  const name = /filename="([a-zA-Z0-9._-]+)"/.exec(response.headers.get('Content-Disposition') || '')?.[1];
  return { blob: await response.blob(), filename: name || 'writing-backup.zip' };
}
