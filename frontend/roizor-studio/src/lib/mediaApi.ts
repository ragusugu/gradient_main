export type MediaObject = {
  id: string;
  owner: string;
  revision: number;
  state: string;
  updated: number;
  body: Record<string, any>;
};
export type MediaEvent = { seq: number; at: number; body: Record<string, any> };
export type MediaCatalog = {
  workflow: any;
  blocks: any[];
  subjects: string[];
  currency: string;
};

export class MediaApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function mediaApi<T = any>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/media${path}`, {
      method,
      credentials: "same-origin",
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new MediaApiError(
      0,
      "The Media service is unavailable. Reconnect after the local service starts.",
    );
  }
  // A proxy or crash can answer with plain text or nothing at all: read the body as text, then JSON when it is JSON
  const raw = await response.text().catch(() => "");
  let value: any = null;
  try {
    value = raw ? JSON.parse(raw) : null;
  } catch {
    value = null;
  }
  if (!response.ok)
    throw new MediaApiError(response.status, errorText(response.status, value));
  if (value === null && raw)
    throw new MediaApiError(response.status, "The Media service sent an answer the Studio can't read. Try again.");
  return value as T;
}

/** A sentence for the person, never a raw parser or proxy message */
function errorText(status: number, value: any): string {
  const detail = value?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length)
    return `Some details aren't valid: ${detail.map((d: any) => d?.msg).filter(Boolean).slice(0, 2).join("; ")}.`;
  if (status === 401) return "Your session has ended. Sign in again.";
  if (status === 403) return "You don't have access to this.";
  if (status === 404) return "That item no longer exists.";
  if (status === 409) return "Someone changed this at the same time. Reload and try again.";
  if (status === 422) return "The request could not be validated.";
  if (status === 502 || status === 503 || status === 504)
    return "The Media service isn't reachable right now. The Studio reconnects when it's back.";
  if (status >= 500) return "The Media service hit an error. Try again in a moment.";
  return "The request didn't go through. Try again.";
}
