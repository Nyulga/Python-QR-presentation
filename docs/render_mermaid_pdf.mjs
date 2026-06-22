import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import playwright from "file:///C:/Users/ApsysTech/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/.pnpm/playwright-core@1.60.0/node_modules/playwright-core/index.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(__dirname, "..");
const mermaidPath = path.join(__dirname, "diagramme_fonctionnement_produit.mmd");
const outputPdf = path.join(__dirname, "Diagramme_fonctionnement_mermaid_A3.pdf");
const { chromium } = playwright;

const code = await fs.readFile(mermaidPath, "utf8");

// The artifact tool can convert Mermaid, but does not expose Mermaid's SVG
// renderer directly. For a faithful printable output we use mermaid from CDN
// when available in Chromium; if blocked, Playwright will fail loudly.
const renderHtml = `<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <style>
    @page { size: A3 landscape; margin: 10mm; }
    html, body {
      margin: 0;
      padding: 0;
      width: 420mm;
      min-height: 297mm;
      background: white;
      font-family: Arial, Helvetica, sans-serif;
    }
    body {
      display: flex;
      align-items: center;
      justify-content: center;
      box-sizing: border-box;
    }
    .wrap {
      width: 400mm;
      height: 277mm;
      display: flex;
      align-items: center;
      justify-content: center;
      overflow: hidden;
    }
    pre.mermaid {
      width: 100%;
      text-align: center;
    }
    svg {
      max-width: 100%;
      max-height: 100%;
    }
    .node rect,
    .node polygon,
    .node path {
      fill: #ffffff !important;
      stroke: #111111 !important;
    }
    .edgePath path,
    .flowchart-link {
      stroke: #111111 !important;
    }
    .arrowheadPath {
      fill: #111111 !important;
      stroke: #111111 !important;
    }
    .edgeLabel,
    .edgeLabel p {
      color: #111111 !important;
      background: #ffffff !important;
    }
    text,
    .label,
    .nodeLabel,
    .edgeLabel {
      color: #111111 !important;
      fill: #111111 !important;
      font-family: Arial, Helvetica, sans-serif !important;
    }
  </style>
</head>
<body>
  <div class="wrap">
    <pre class="mermaid">${code.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;")}</pre>
  </div>
  <script type="module">
    import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
    mermaid.initialize({
      startOnLoad: true,
      securityLevel: "loose",
      theme: "base",
      flowchart: { curve: "basis", htmlLabels: true },
      themeVariables: {
        background: "#ffffff",
        mainBkg: "#ffffff",
        primaryColor: "#ffffff",
        primaryBorderColor: "#111111",
        primaryTextColor: "#111111",
        lineColor: "#111111",
        textColor: "#111111",
        fontFamily: "Arial, Helvetica, sans-serif"
      }
    });
    await mermaid.run();
    window.__MERMAID_DONE__ = true;
  </script>
</body>
</html>`;

const htmlPath = path.join(__dirname, "Diagramme_fonctionnement_mermaid_A3.html");
await fs.writeFile(htmlPath, renderHtml, "utf8");

const browser = await chromium.launch({
  headless: true,
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
});
try {
  const page = await browser.newPage({ viewport: { width: 1587, height: 1123 }, deviceScaleFactor: 1 });
  await page.goto(`file:///${htmlPath.replaceAll("\\", "/")}`, { waitUntil: "networkidle", timeout: 60000 });
  await page.waitForFunction("window.__MERMAID_DONE__ === true", { timeout: 60000 });
  await page.pdf({
    path: outputPdf,
    format: "A3",
    landscape: true,
    printBackground: true,
    margin: { top: "10mm", right: "10mm", bottom: "10mm", left: "10mm" },
  });
} finally {
  await browser.close();
}

console.log(outputPdf);
