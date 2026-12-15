import { test } from "node:test";
import assert from "node:assert/strict";
import { linkProblem } from "../src/lib/wiring.ts";

const catalog = {
  workflow: { steps: [{ id: "a" }, { id: "b", inputs: { x: "$a.x" } }, { id: "c" }] },
  blocks: [
    { step_id: "a", manifest: { inputs: [], outputs: [{ name: "x", type: "list[str]" }, { name: "y", type: "int" }] } },
    { step_id: "b", manifest: { inputs: [{ name: "x", type: "list[str]" }], outputs: [{ name: "z", type: "str" }] } },
    { step_id: "c", manifest: { inputs: [{ name: "y", type: "str" }, { name: "z", type: "str" }], outputs: [] } },
  ],
};

test("a wired link is allowed", () => assert.equal(linkProblem(catalog, "a", "b"), null));
test("same name and type is allowed", () => assert.equal(linkProblem(catalog, "b", "c"), null));
test("a type that differs is refused", () => assert.match(linkProblem(catalog, "a", "c"), /no input/));
test("backward and self links are refused", () => {
  assert.match(linkProblem(catalog, "c", "a"), /only goes forward/);
  assert.match(linkProblem(catalog, "a", "a"), /itself/);
});

test("a link names the fields it carries", async () => {
  const { linkFields } = await import("../src/lib/wiring.ts");
  assert.deepEqual(linkFields(catalog, "a", "b"), ["x"]);
  assert.deepEqual(linkFields(catalog, "b", "c"), ["z"]);
  assert.deepEqual(linkFields(catalog, "a", "c"), []);
});
