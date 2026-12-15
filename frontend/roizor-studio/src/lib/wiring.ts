/**
 * The rule for a connection between two steps of a Media pipeline, read from the catalog (each block's manifest).
 * A link from A to B is allowed when A runs before B and B has an input that A gives: the workflow already
 * wires it (`$A.field`), or an output of A has the same name and type as an input of B.
 * Returns why a link is refused, or null when it is allowed.
 */
type Port = { name: string; type: string };
type Catalog = { workflow: { steps: any[] }; blocks: any[] };

const ports = (catalog: Catalog, stepId: string, side: "inputs" | "outputs"): Port[] =>
  (catalog.blocks.find((b) => b.step_id === stepId)?.manifest?.[side] ?? []) as Port[];

export function linkProblem(catalog: Catalog, from: string, to: string): string | null {
  if (from === to) return "A block cannot connect to itself";
  const steps = catalog.workflow.steps;
  const a = steps.findIndex((s) => s.id === from);
  const b = steps.findIndex((s) => s.id === to);
  if (a < 0 || b < 0) return "Not a step of this pipeline";
  if (a > b) return `${to} runs before ${from}: a connection only goes forward`;
  const wired = Object.values(steps[b].inputs ?? {}).some((v) => typeof v === "string" && v.startsWith(`$${from}.`));
  if (wired) return null;
  const given = ports(catalog, from, "outputs");
  const fits = ports(catalog, to, "inputs").some((i) => given.some((o) => o.name === i.name && o.type === i.type));
  return fits ? null : `${to} has no input that ${from} gives`;
}

/** The fields a link carries: the inputs of `to` that the workflow takes from `from`, or else those that match an output of `from` */
export function linkFields(catalog: Catalog, from: string, to: string): string[] {
  const step = catalog.workflow.steps.find((s) => s.id === to);
  const wired = Object.entries(step?.inputs ?? {})
    .filter(([, v]) => typeof v === "string" && v.startsWith(`$${from}.`))
    .map(([name]) => name);
  if (wired.length) return wired;
  const given = ports(catalog, from, "outputs");
  return ports(catalog, to, "inputs").filter((i) => given.some((o) => o.name === i.name && o.type === i.type)).map((i) => i.name);
}
