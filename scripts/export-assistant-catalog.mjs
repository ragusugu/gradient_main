// Read the existing static UI taxonomy without changing any frontend file.
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import crypto from "node:crypto";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const source = "frontend/roizor-studio/src/data/taxonomy.ts";
const text = fs.readFileSync(path.join(root, source), "utf8");
const marker = "export const businessAreas: BusinessArea[] = ";
const start = text.indexOf(marker);
const end = text.indexOf("\n];", start);
if (start < 0 || end < 0) throw new Error("Unsupported taxonomy export shape");
const expression = text.slice(start + marker.length, end + 2);
const icons = Object.fromEntries([...expression.matchAll(/\b\w+Icon\b/g)].map(([name]) => [name, null]));
const sb = (id, name, type, description) => ({ id, name, type, description });
const areas = vm.runInNewContext(expression, { ...icons, sb }, { timeout: 500 });
if (!Array.isArray(areas) || !areas.length || areas.some(a => !a.id || !a.name || !Array.isArray(a.subjectAreas))) {
  throw new Error("Invalid business area registry");
}
const clean = value => Array.isArray(value) ? value.map(clean) :
  value && typeof value === "object" ? Object.fromEntries(Object.entries(value).filter(([key]) => key !== "icon").map(([key, item]) => [key, clean(item)])) : value;
const registry = {
  schema_version: "1.0", source,
  source_hash: crypto.createHash("sha256").update(text).digest("hex"),
  business_areas: clean(areas).map(area => ({ ...area, capability: area.id === "media" ? "connected" : "prototype" })),
};
fs.mkdirSync(path.join(root, "knowledge"), { recursive: true });
fs.writeFileSync(path.join(root, "knowledge/catalog.json"), JSON.stringify(registry, null, 2) + "\n");
console.log(`Exported ${areas.length} business areas. Frontend files were read only.`);
