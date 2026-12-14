import { sha256 } from "@noble/hashes/sha2.js";

/** Same-origin product gateway only. No provider credentials enter the browser. */
export type RagContext = {
  business_area_id: string;
  screen: "setup" | "design" | "data" | "report" | "runs" | "manage" | "general";
  subject_ids?: string[];
  spec_id?: string;
  run_id?: string;
  dataset_id?: string;
  step_id?: string;
  channel_id?: string;
  title_id?: string;
  territory?: string;
  context_version: string;
};
export type DraftPreview = {
  title: string;
  nodes: Record<string, unknown>[];
  edges: Record<string, unknown>[];
  values: Record<string, unknown>;
};
export type RagCitation = { label?: string; source_id: string; title: string; version: string; uri: string; excerpt: string; observed_at: string; live: boolean };
export type RagAnswer = {
  contract_version: string;
  conversation_id: string;
  status: "answered" | "needs_context" | "insufficient_evidence" | "unavailable";
  text: string;
  points: string[];
  citations: RagCitation[];
  suggested_questions: string[];
  scope: { principal_id: string; business_area_id: string };
  context_version: string;
  retrieval: Record<string, unknown>;
  usage: Record<string, unknown>;
};
export type AskOptions = { signal?: AbortSignal; onProgress?: (message: string) => void };
export type AssistantSelection = Omit<RagContext, "context_version">;
export type SavedTurn = { question: string; answer: string; points?: string[]; citations?: RagCitation[] };
export type ConversationSummary = { id: string; title: string; updated: string };
export type ConversationPage = { conversations: ConversationSummary[]; next_offset: number | null };
const prefix = "/api/media/assistant";

/** Keep every distinct supporting passage when several chunks cite one source. */
export function groupCitations(values: RagCitation[]): RagCitation[] {
  const groups = new Map<string, { source: RagCitation; labels: Set<string>; excerpts: Set<string> }>();
  for (const source of values) {
    const id = `${source.source_id}:${source.version}`;
    const group = groups.get(id) ?? { source, labels: new Set<string>(), excerpts: new Set<string>() };
    if (source.label) group.labels.add(source.label);
    if (source.excerpt) group.excerpts.add(source.excerpt);
    groups.set(id, group);
  }
  return [...groups.values()].map(({ source, labels, excerpts }) => ({ ...source, label: [...labels].join(", "), excerpt: [...excerpts].join("\n\n") }));
}

/** Render structured evidence without changing the original citation or copy payload. */
export function readableSource(text: string): string {
  if (!/^\s*[\[{]/.test(text)) return text;
  const format = (value: unknown, depth = 0): string => {
    if (value === null) return "Not specified";
    if (typeof value !== "object") return String(value);
    if (depth > 6) return "See original source";
    if (Array.isArray(value)) {
      return value.map(item => "• " + format(item, depth + 1)).join("\n");
    }
    const fields = Object.entries(value);
    if (fields.length === 3 && "name" in value && "capability" in value && "id" in value &&
        fields.every(([, item]) => typeof item === "string")) {
      return `${value.name} (${value.id}) — ${value.capability}`;
    }
    return fields.map(([key, item]) => {
      const label = key.replaceAll("_", " ").replace(/^./, c => c.toUpperCase());
      return label + ": " + format(item, depth + 1);
    }).join(" · ");
  };
  try {
    return format(JSON.parse(text)) || text;
  } catch {
    // Grouped citations can contain multiple complete passages.
    const passages = text.split("\n\n");
    return passages.length > 1 ? passages.map(readableSource).join("\n\n") : text;
  }
}

/** Only the authenticated product source reader is a navigable citation. */
export function sourceHref(uri: string, version?: string): string | undefined {
  if (!/^\/api\/media\/assistant\/sources\/[a-f0-9]+(?:\?|$)/.test(uri)) return undefined;
  const url = new URL(uri, "https://studio.invalid");
  if (url.origin !== "https://studio.invalid" || url.hash) return undefined;
  if (version) url.searchParams.set("version", version);
  return url.pathname + url.search;
}

/** A failed assistant request, with the HTTP status that caused it */
export class AssistantRequestError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = "AssistantRequestError";
  }
}

function failed(status: number): AssistantRequestError {
  if (status === 401) return new AssistantRequestError("Your session has expired. Sign in and ask again.", status);
  if (status === 403) return new AssistantRequestError("You do not have permission to use the selected context.", status);
  if (status === 404) return new AssistantRequestError("The selected context is no longer available to your account. Select it again and ask.", status);
  if (status === 409) return new AssistantRequestError("The selected workflow or source changed. Refresh the selection and ask again.", status);
  if (status === 413) return new AssistantRequestError("The draft is too large to preview. Save it or select a smaller scope and ask again.", status);
  if (status === 400 || status === 422) return new AssistantRequestError("The assistant request is invalid. Check the selected context and ask again.", status);
  if (status === 429) return new AssistantRequestError("Too many assistant requests. Wait a moment and try again.", status);
  if (status >= 500) return new AssistantRequestError("The assistant service is unavailable. Please try again when the backend is ready.", status);
  return new AssistantRequestError("The assistant could not process this request. Check it and try again.", status);
}

export async function ensureAssistantSession(email: string, signal?: AbortSignal): Promise<{ renewed: boolean; expires?: number }> {
  const current = await fetch("/api/media/session", { credentials: "same-origin", signal });
  if (current.ok) {
    const session = await current.json();
    if (session.email === email) return { renewed: false, expires: session.expires };
  }
  const response = await fetch("/api/media/session", {
    method: "POST", credentials: "same-origin", signal,
    headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email }),
  });
  if (!response.ok) throw failed(response.status);
  const session = await response.json();
  if (session.email !== email) throw new Error("Your sign-in changed. Ask again in your current account.");
  return { renewed: true, expires: session.expires };
}

async function verifyPrincipal(scope: RagAnswer["scope"] | undefined, email: string, area: string): Promise<void> {
  const bytes = new TextEncoder().encode(JSON.stringify(email.trim().toLowerCase()));
  // HTTP IP origins lack SubtleCrypto. Hash the same bytes locally so account
  // verification remains available there as well as on HTTPS and localhost.
  const subtle = globalThis.crypto?.subtle;
  const hash = subtle ? new Uint8Array(await subtle.digest("SHA-256", bytes)) : sha256(bytes);
  const principal = Array.from(hash, (v) => v.toString(16).padStart(2, "0")).join("");
  if (scope?.principal_id !== principal || scope?.business_area_id !== area) {
    throw new Error("Your account or business context changed. Ask again in the current context.");
  }
}

export async function verifyAnswerScope(answer: RagAnswer, email: string, context: RagContext): Promise<void> {
  if (typeof answer.contract_version !== "string" || answer.contract_version.split(".")[0] !== "1") throw new Error("The assistant response version is not supported.");
  await verifyPrincipal(answer.scope, email, context.business_area_id);
  if (answer.context_version !== context.context_version)
    throw new Error("Your account or business context changed. Ask again in the current context.");
  if (!Array.isArray(answer.citations) || !answer.citations.every((c) => [c.source_id,c.title,c.version,c.uri,c.excerpt].every((v) => typeof v === "string")) || typeof answer.text !== "string" || !Array.isArray(answer.points) || !Array.isArray(answer.suggested_questions)) {
    throw new Error("The assistant returned an unsupported response. Please try again.");
  }
}

/** Parses split UTF-8/SSE frames and requires an explicit validated final event. */
export async function readAssistantStream(response: Response, options: AskOptions = {}): Promise<RagAnswer> {
  if (!response.ok) throw failed(response.status);
  if (!response.body) throw new Error("The assistant response was interrupted. Please ask again.");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      if (options.signal?.aborted) throw new DOMException("Request cancelled", "AbortError");
      const part = await reader.read();
      buffer += decoder.decode(part.value, { stream: !part.done });
      if (buffer.length > 1_000_000) throw new Error("The assistant response exceeded its supported size.");
      let match: RegExpExecArray | null;
      while ((match = /\r?\n\r?\n/.exec(buffer))) {
        const frame = buffer.slice(0, match.index);
        buffer = buffer.slice(match.index + match[0].length);
        const lines = frame.split(/\r?\n/);
        const event = lines.find((line) => line.startsWith("event:"))?.slice(6).trim();
        const data = lines.filter((line) => line.startsWith("data:")).map((line) => line.slice(5).trimStart()).join("\n");
        if (!data || !event) continue;
        const value = JSON.parse(data);
        if (event === "progress" && typeof value?.message === "string") options.onProgress?.(value.message);
        if (event === "error") {
          const status = value?.status;
          const unavailable = value?.code === "service_unavailable" && status >= 500 && status < 600;
          const requestFailed = value?.code === "request_failed" && status >= 400 && status < 500;
          if (Number.isInteger(status) && (unavailable || requestFailed)) throw failed(status);
          throw new Error("The assistant could not complete this request. Please try again.");
        }
        // The final event is terminal; do not wait for a proxy to close the socket.
        if (event === "final") return value as RagAnswer;
      }
      if (part.done) break;
    }
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
  throw new Error("The assistant response was interrupted. Please ask again.");
}

export async function askAssistant(email: string, question: string, context: RagContext, options: AskOptions, conversationId?: string, preview?: DraftPreview, sessionExpires?: number): Promise<RagAnswer & { sessionExpires?: number }> {
  const session = await ensureAssistantSession(email, options.signal);
  const canContinue = !session.renewed && session.expires === sessionExpires;
  const response = await fetch(`${prefix}/messages`, {
    method: "POST", credentials: "same-origin", signal: options.signal,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, context, conversation_id: canContinue ? conversationId : undefined, preview, stream: true }),
  });
  const answer = await readAssistantStream(response, options);
  await verifyAnswerScope(answer, email, context);
  return { ...answer, sessionExpires: session.expires };
}

async function historyRequest<T>(email: string, area: string, params: Record<string, string>, signal: AbortSignal): Promise<T> {
  await ensureAssistantSession(email, signal);
  const query = new URLSearchParams({ business_area_id: area, ...params });
  const response = await fetch(`${prefix}/history?${query}`, { credentials: "same-origin", signal, cache: "no-store" });
  if (!response.ok) throw failed(response.status);
  const result = await response.json() as T & { scope?: RagAnswer["scope"] };
  await verifyPrincipal(result.scope, email, area);
  return result;
}

export const listConversations = (email: string, area: string, offset: number, signal: AbortSignal) =>
  historyRequest<ConversationPage>(email, area, { offset: String(offset) }, signal);

export const readConversation = (email: string, area: string, id: string, signal: AbortSignal) =>
  historyRequest<{ messages: SavedTurn[] }>(email, area, { conversation_id: id }, signal);

export async function assistantSuggestions(email: string, context: RagContext, signal: AbortSignal): Promise<string[]> {
  await ensureAssistantSession(email, signal);
  const response = await fetch(`${prefix}/suggestions`, {
    method: "POST", credentials: "same-origin", signal,
    headers: { "Content-Type": "application/json" }, body: JSON.stringify(context),
  });
  if (!response.ok) throw failed(response.status);
  const value = await response.json();
  return Array.isArray(value.questions) ? value.questions.filter((q: unknown): q is string => typeof q === "string") : [];
}
