// SpaghUI web entry shared by both CreaPrompt nodes.
// The original CreaPrompt script runs unchanged on a small adapter (./spaghui/) that
// provides the ComfyUI app/api and LiteGraph node objects on top of SpaghUI's render API.
// SpaghUI serves this file once per node type (/nodes/<kind>/web/...): always load the
// adapter and the script from one canonical URL so both nodes share one runtime.
const BASE = "/nodes/creaprompt_dynamic/web/";
const SCRIPTS = ["dynamique-ui.js"];
const runtime = await import(`${BASE}spaghui/app.js`);
const boot = (globalThis.__creaPromptBoot ??= (async () => {
  const info = await fetch("/creaprompt/__object_info", { cache: "no-store" }).then(response => response.json());
  await runtime.start(info, SCRIPTS.map(script => BASE + script));
  return info;
})());
const objectInfo = await boot;

// Both nodes use SpaghUI's text layout (text boxes follow the node size). That layout gives
// each text box at least 126 px, which makes the nodes start very tall: smaller minimums for
// these nodes only. The extra height goes to the text boxes (Multi prompts takes most of
// it), not to the adapter's widget area, which keeps its natural size.
if (!document.getElementById("creaprompt-text-layout")) {
  const MULTI = '.node:has(textarea[data-param="Multi_prompts"])';
  const CREA = `:is(${MULTI}, .node:has(textarea[data-param="Enhancer_instruction"]))`;
  const style = document.createElement("style");
  style.id = "creaprompt-text-layout";
  style.textContent = `
${CREA} .large-editor .field-control textarea { min-height: 40px; }
${CREA}:not(.has-height) .large-editor textarea { height: 52px; }
${MULTI}:not(.has-height) .large-editor textarea[data-param="Multi_prompts"] { height: 110px; }
${CREA}.has-height .large-editor .field-control { display: flex; flex-direction: column; gap: 5px; }
${CREA}.has-height .large-editor textarea { flex: 1 1 40px; height: auto; min-height: 40px; }
${MULTI}.has-height .large-editor:has(textarea[data-param="Multi_prompts"]) { flex: 3; }
${CREA}.has-height .node-extension { flex: none !important; }
${CREA} .node-extension:has(> .comfy-bridge-node:empty) { display: none; }
`;
  document.head.append(style);
}

export function render(panel, ctx) {
  const info = Object.values(objectInfo).find(item => item.spaghui_kind === ctx.type);
  if (!info) throw new Error(`Unknown CreaPrompt node: ${ctx.type}`);
  runtime.render(panel, ctx, info);
}
