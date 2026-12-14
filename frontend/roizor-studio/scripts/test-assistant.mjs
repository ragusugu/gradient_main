import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { fileURLToPath, pathToFileURL } from "node:url";
import { resolve, join } from "node:path";
import { createHash, webcrypto } from "node:crypto";

const root = fileURLToPath(new URL("../", import.meta.url));
const out = fileURLToPath(new URL("../node_modules/.tmp/assistant-ui-unit/", import.meta.url));
mkdirSync(out, { recursive: true });
writeFileSync(join(out, "package.json"), '{"type":"module"}');
const pkg = JSON.parse(readFileSync(join(root, "node_modules/typescript/package.json"), "utf8"));
execFileSync(process.execPath, [join(root, "node_modules/typescript", pkg.bin.tsc), "--ignoreConfig", "--target", "ES2023", "--module", "ESNext", "--moduleResolution", "Bundler", "--lib", "ES2023,DOM", "--skipLibCheck", "--outDir", out, resolve(root, "src/lib/assistantApi.ts")], { cwd: root, stdio: "pipe" });
const api = await import(pathToFileURL(join(out, "assistantApi.js")).href);

test("source grouping retains each supporting passage without duplicating excerpts", () => {
  const base = { source_id: "catalog", version: "v1", title: "Catalog", uri: "/api/media/assistant/sources/abc", observed_at: "today", live: false };
  const result = api.groupCitations([
    { ...base, label: "S1", excerpt: "Marketing includes Campaign performance." },
    { ...base, label: "S2", excerpt: "Media includes Rights and contracts." },
    { ...base, label: "S3", excerpt: "Media includes Rights and contracts." },
  ]);
  assert.equal(result.length, 1);
  assert.equal(result[0].label, "S1, S2, S3");
  assert.equal(result[0].excerpt, "Marketing includes Campaign performance.\n\nMedia includes Rights and contracts.");
  assert.equal(api.groupCitations([{...base, excerpt:"one"}, {...base, version:"v2", excerpt:"two"}]).length, 2);
});

test("structured evidence is readable without changing prose or incomplete excerpts", () => {
  assert.equal(api.readableSource('[{"name":"Media","id":"media","capability":"connected"}]\n\nGuide'), "• Media (media) — connected\n\nGuide");
  assert.equal(api.readableSource('[{"name":"Media","is_live":false,"runs":0}]'), "• Name: Media · Is live: false · Runs: 0");
  for (const text of ["Plain text", "[1] Citation", '{"name":']) assert.equal(api.readableSource(text), text);
});

test("full source navigation accepts only the authenticated same-origin source reader", () => {
  assert.equal(api.sourceHref("/api/media/assistant/sources/abc123?business_area_id=media"), "/api/media/assistant/sources/abc123?business_area_id=media");
  for (const uri of ["https://example.com/", "//example.com", "javascript:alert(1)", "/api/media/assistant/sources/abc/../../session", "/api/media/assistant/sources/abc#x", ""]) assert.equal(api.sourceHref(uri), undefined);
});
if (!globalThis.crypto) globalThis.crypto = webcrypto;
test("opening the full source uses the version saved with the citation", () => {
  const href = api.sourceHref("/api/media/assistant/sources/abc?version=new&business_area_id=media", "original");
  const params = new URL(href, "http://localhost").searchParams;
  assert.equal(params.get("version"), "original");
  assert.equal(params.get("business_area_id"), "media");
});
const context = { business_area_id: "media", screen: "general", context_version: "v1" };
const principal = Buffer.from(await webcrypto.subtle.digest("SHA-256", new TextEncoder().encode(JSON.stringify("alice@example.test")))).toString("hex");
const answer = { contract_version: "1.0", conversation_id: "one", status: "answered", text: "Authorized data – explained in English.", points: [], citations: [], suggested_questions: [], scope: { principal_id: principal, business_area_id: "media" }, context_version: "v1" };
function streamed(text) {
  const bytes = new TextEncoder().encode(text);
  return new Response(new ReadableStream({ start(controller) { for (const byte of bytes) controller.enqueue(new Uint8Array([byte])); controller.close(); } }));
}
test("split UTF-8 and CRLF SSE frames retain progress and final answer", async () => {
  const progress = [];
  const result = await api.readAssistantStream(streamed(`event: progress\r\ndata: {"message":"Reading sources"}\r\n\r\nevent: final\r\ndata: ${JSON.stringify(answer)}\r\n\r\n`), { onProgress: (value) => progress.push(value) });
  assert.equal(result.text, answer.text);
  assert.deepEqual(progress, ["Reading sources"]);
});
test("an interrupted stream never becomes a fabricated answer", async () => {
  await assert.rejects(api.readAssistantStream(streamed('event: progress\ndata: {"message":"Reading"}\n\n')), /interrupted/);
});
test("a validated final event completes without waiting for connection EOF", async () => {
  let cancelled = false;
  const response = new Response(new ReadableStream({
    start(controller) { controller.enqueue(new TextEncoder().encode(`event: final\ndata: ${JSON.stringify(answer)}\n\n`)); },
    cancel() { cancelled = true; },
  }));
  const result = await api.readAssistantStream(response);
  assert.equal(result.text, answer.text);
  assert.equal(cancelled, true);
});
test("stream errors do not display raw server content", async () => {
  await assert.rejects(api.readAssistantStream(streamed('event: error\ndata: {"message":"private server details"}\n\n')), (error) => !error.message.includes("private server details"));
});

for (const status of [500, 502, 503, 504]) {
  test(`streaming service unavailability retains status ${status} for local fallback`, async () => {
    const payload = { code: "service_unavailable", status, message: "private server details" };
    await assert.rejects(
      api.readAssistantStream(streamed(`event: error\ndata: ${JSON.stringify(payload)}\n\n`)),
      (error) => error instanceof api.AssistantRequestError &&
        error.status === status && !error.message.includes("private server details"),
    );
  });
}

for (const [status, message] of [
  [401, /session has expired/i], [403, /permission/i], [404, /context/i],
  [409, /changed/i], [413, /too large/i], [422, /invalid/i], [429, /too many/i],
]) {
  test(`streaming request failure ${status} preserves its message without availability fallback`, async () => {
    const payload = { code: "request_failed", status, message: "private server details" };
    await assert.rejects(
      api.readAssistantStream(streamed(`event: error\ndata: ${JSON.stringify(payload)}\n\n`)),
      (error) => error instanceof api.AssistantRequestError &&
        error.status === status && error.status < 500 && message.test(error.message) &&
        !error.message.includes("private server details"),
    );
  });
}

for (const payload of [
  { code: "generation_failed", status: 500 },
  { code: "service_unavailable", status: 401 },
  { code: "service_unavailable", status: "503" },
  { code: "request_failed", status: 500 },
  { code: "unknown", status: 503 },
]) {
  test(`unclassified stream error ${JSON.stringify(payload)} cannot enable local fallback`, async () => {
    await assert.rejects(
      api.readAssistantStream(streamed(`event: error\ndata: ${JSON.stringify(payload)}\n\n`)),
      (error) => error instanceof Error &&
        !(error instanceof api.AssistantRequestError) && !(error instanceof TypeError),
    );
  });
}
test("a cancelled request stops stream processing", async () => {
  const controller = new AbortController(); controller.abort();
  await assert.rejects(api.readAssistantStream(streamed(''), { signal: controller.signal }), { name: "AbortError" });
});
test("account, area, context and response version are checked before display", async () => {
  await api.verifyAnswerScope(answer, "alice@example.test", context);
  for (const invalid of [{ ...answer, scope: { ...answer.scope, principal_id: "another-account" } }, { ...answer, scope: { ...answer.scope, business_area_id: "finance" } }, { ...answer, context_version: "old" }, { ...answer, contract_version: "2.0" }]) {
    await assert.rejects(api.verifyAnswerScope(invalid, "alice@example.test", context));
  }
});

test("HTTP without SubtleCrypto still verifies account, area and context", async () => {
  const descriptor = Object.getOwnPropertyDescriptor(globalThis, "crypto");
  try {
    Object.defineProperty(globalThis, "crypto", { configurable: true, value: { getRandomValues: webcrypto.getRandomValues.bind(webcrypto) } });
    for (const email of [" Alice@Example.Test ", "தமிழ்@example.test", `${"a".repeat(90)}@example.test`]) {
      const expected = createHash("sha256").update(JSON.stringify(email.trim().toLowerCase()), "utf8").digest("hex");
      const scoped = { ...answer, scope: { ...answer.scope, principal_id: expected } };
      await api.verifyAnswerScope(scoped, email, context);
      for (const invalid of [{ ...scoped, scope: { ...scoped.scope, principal_id: "another-account" } }, { ...scoped, scope: { ...scoped.scope, business_area_id: "finance" } }, { ...scoped, context_version: "old" }]) {
        await assert.rejects(api.verifyAnswerScope(invalid, email, context), /account or business context changed/);
      }
    }
  } finally {
    if (descriptor) Object.defineProperty(globalThis, "crypto", descriptor);
    else delete globalThis.crypto;
  }
});

test("a streamed assistant answer completes on HTTP without SubtleCrypto", async () => {
  const descriptor = Object.getOwnPropertyDescriptor(globalThis, "crypto");
  const originalFetch = globalThis.fetch;
  try {
    Object.defineProperty(globalThis, "crypto", { configurable: true, value: { getRandomValues: webcrypto.getRandomValues.bind(webcrypto) } });
    globalThis.fetch = async (url) => url === "/api/media/session"
      ? new Response(JSON.stringify({ email: "alice@example.test" }))
      : streamed(`event: final\ndata: ${JSON.stringify(answer)}\n\n`);
    const result = await api.askAssistant("alice@example.test", "Explain this product", context, {});
    assert.equal(result.text, answer.text);
    assert.equal(result.conversation_id, answer.conversation_id);
  } finally {
    globalThis.fetch = originalFetch;
    if (descriptor) Object.defineProperty(globalThis, "crypto", descriptor);
    else delete globalThis.crypto;
  }
});
test("a mismatched cookie session is replaced before asking", async () => {
  const original = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (url, options) => { calls.push([url, options]); return new Response(JSON.stringify({ email: options.method === "POST" ? "alice@example.test" : "bob@example.test" })); };
  try {
    await api.ensureAssistantSession("alice@example.test");
    assert.equal(calls.length, 2);
    assert.equal(calls[1][1].credentials, "same-origin");
    assert.equal(JSON.parse(calls[1][1].body).email, "alice@example.test");
  } finally { globalThis.fetch = original; }
});
test("a conversation from an expired session stays out of a fresh request", async () => {
  const original = globalThis.fetch;
  const submissions = [];
  globalThis.fetch = async (url, options) => {
    if (url === "/api/media/session") return Response.json({ email: "alice@example.test", expires: 2000 });
    submissions.push(JSON.parse(options.body));
    return streamed(`event: final\ndata: ${JSON.stringify(answer)}\n\n`);
  };
  try {
    const fresh = await api.askAssistant("alice@example.test", "New question", context, {}, "expired", undefined, 1000);
    assert.equal(fresh.sessionExpires, 2000);
    assert.equal(submissions[0].conversation_id, undefined);
    await api.askAssistant("alice@example.test", "Follow-up", context, {}, fresh.conversation_id, undefined, fresh.sessionExpires);
    assert.equal(submissions[1].conversation_id, fresh.conversation_id);
  } finally { globalThis.fetch = original; }
});
