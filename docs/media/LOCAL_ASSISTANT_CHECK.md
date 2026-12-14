# Local Assistant check · 14 December 2026

Playwright MCP opened Studio at http://localhost:5173 and continued through the prototype email sign-in. On New use case, the Assistant question “What can this product help me do?” returned a Local guide response.

The browser checks the Media session before forwarding a question. GET and POST /api/media/session returned HTTP 500. The question never reached retrieval or model generation. The page could still answer from its built-in guide.

Media health reported PostgreSQL and Assistant health reported ready. Both database URLs target Azure PostgreSQL but override the connection address to 127.0.0.1:15434. A local TCP check returned connection refused. A running process alone does not prove database connectivity.

## Direct VPN test

Both configured roles connected directly on port 5432 with verify-full. Read-only checks on objects and assistant.sources succeeded and PostgreSQL confirmed TLS. Both hostnames resolved to public addresses. The local source address of each direct connection matched the active OpenVPN Connect TAP adapter. No Azure access change was needed. These probes used temporary connection options only.

## Local rehost after merging main

The Media and Assistant processes started with direct VPN settings in their process environment. The saved .env still points at the old tunnel. Browser session creation and Assistant suggestions returned HTTP 200. The setup question about defining a workflow received a reply with two sources in 11.3 seconds. One excerpt still described Archive, so the product guide now describes FAST channels, Trends and Predict.
