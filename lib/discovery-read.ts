export class InvalidSearch extends Error {}

export class ArchiveError extends Error {
  readonly status: number;
  constructor(status: number) {
    super(String(status));
    this.status = status;
  }
}

async function readJson<T>(url: string, signal: AbortSignal): Promise<T> {
  const res = await fetch(url, { signal });
  if (res.status === 400) throw new InvalidSearch((await res.json()).error);
  if (!res.ok) throw new ArchiveError(res.status);
  return res.json();
}

// Keep the caller's signal for superseded searches. A timeout must still
// reach the active caller's error handler so it can offer a retry.
export async function getDiscovery<T>(url: string, signal: AbortSignal): Promise<T> {
  if (signal.aborted) throw signal.reason;
  const request = new AbortController();
  const cancel = () => request.abort();
  const timer = setTimeout(cancel, 30_000);
  signal.addEventListener("abort", cancel);
  try {
    // Bound both headers and JSON even if a read ignores cancellation.
    const stopped = new Promise<never>((_, reject) => {
      request.signal.addEventListener("abort", () => reject(request.signal.reason), { once: true });
    });
    return await Promise.race([readJson<T>(url, request.signal), stopped]);
  } finally {
    clearTimeout(timer);
    signal.removeEventListener("abort", cancel);
  }
}
