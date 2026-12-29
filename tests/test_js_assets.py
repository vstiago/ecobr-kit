from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

ASSETS_DIR = Path(__file__).resolve().parents[1] / "src" / "ecobr_kit" / "assets"
JS_DIR = ASSETS_DIR / "js"


def test_all_js_assets_pass_node_syntax_check() -> None:
    node = shutil.which("node")
    assert node is not None, "Node.js obrigatório para validar assets JS"
    js_files = sorted(JS_DIR.glob("*.js"))
    assert len(js_files) == 15
    for js_file in js_files:
        proc = subprocess.run([node, "--check", str(js_file)], capture_output=True, text=True)
        assert proc.returncode == 0, f"Erro de sintaxe em {js_file.name}: {proc.stderr}"


def test_js_modules_behavioral_contracts() -> None:
    node = shutil.which("node")
    assert node is not None

    script = r"""
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";

const assetsDir = process.argv[1];
const jsDir = path.join(assetsDir, "js");
const registry = JSON.parse(
  fs.readFileSync(path.join(assetsDir, "registry", "ecosystem.json"), "utf8"),
);

// 1. ecosystem.json invariants
assert.equal(registry.sites.length, 7);
for (const s of registry.sites) {
  assert.ok(s.id && s.url.startsWith("https://") && s.repoUrl.startsWith("https://"));
}

// 2. theme-init.js classic IIFE
{
  const attrs = {};
  const root = {
    dataset: {},
    setAttribute(k, v) { attrs[k] = v; },
    removeAttribute(k) { delete attrs[k]; },
  };
  const store = { "ecobr:theme": '"dark"', "ecobr:font": "lg" };
  const code = fs.readFileSync(path.join(jsDir, "theme-init.js"), "utf8");
  vm.runInNewContext(code, {
    window: { localStorage: { getItem: (k) => store[k] ?? null } },
    document: { documentElement: root, currentScript: { dataset: {} } },
  });
  assert.equal(attrs["data-theme"], "dark");
  assert.equal(root.dataset.fontScale, "lg");
}

// 3. prefs.js reactive preferences (tri-state & storage/pageshow)
const prefs = await import(path.join(jsDir, "prefs.js"));
{
  const attrs = {};
  const storeData = new Map();
  const winListeners = {};
  const root = {
    dataset: {},
    setAttribute(k, v) { attrs[k] = v; },
    removeAttribute(k) { delete attrs[k]; },
  };
  const fakeWin = {
    localStorage: {
      getItem: (k) => storeData.get(k) ?? null,
      setItem: (k, v) => storeData.set(k, String(v)),
      removeItem: (k) => storeData.delete(k),
    },
    matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
    addEventListener: (ev, fn) => { (winListeners[ev] = winListeners[ev] || []).push(fn); },
    removeEventListener: () => {},
    dispatchEvent: () => {},
    CustomEvent: class CustomEvent {
      constructor(t, i) { this.type = t; this.detail = i?.detail; }
    },
  };
  const btn = {
    textContent: "",
    setAttribute() {},
    addEventListener() {},
    removeEventListener() {},
  };
  const ctrl = prefs.initEcoPrefs({
    cycle: "tri",
    themeButton: btn,
    win: fakeWin,
    doc: { documentElement: root },
  });
  assert.equal(ctrl.getThemeMode(), "auto");
  ctrl.cycleTheme();
  assert.equal(ctrl.getThemeMode(), "dark");
  assert.equal(storeData.get(prefs.ECO_THEME_KEY), "dark");
  assert.equal(btn.textContent, "Tema: Escuro");
  storeData.set(prefs.ECO_THEME_KEY, "light");
  winListeners.storage.forEach((fn) => fn({ key: null }));
  assert.equal(ctrl.getThemeMode(), "light");
  ctrl.destroy();
}

// 4. eco-shell.js Micro-Bar & Command Palette
const shell = await import(path.join(jsDir, "eco-shell.js"));
{
  assert.equal(shell.normalizeSearchText("13º Salário & Médica"), "13o salario medica");
  function makeMockEl(tag) {
    const attrs = {};
    const listeners = {};
    return {
      tagName: tag.toUpperCase(),
      children: [],
      className: "",
      textContent: "",
      href: "",
      open: false,
      value: "",
      classList: { add() {}, toggle() {} },
      setAttribute(k, v) { attrs[k] = String(v); },
      getAttribute(k) { return attrs[k] ?? null; },
      removeAttribute(k) { delete attrs[k]; },
      appendChild(ch) { this.children.push(ch); },
      addEventListener(ev, fn) { (listeners[ev] = listeners[ev] || []).push(fn); },
      removeEventListener() {},
      dispatch(ev, o) { (listeners[ev] || []).forEach((fn) => fn(o || {})); },
      focus() {},
      remove() {},
    };
  }
  const host = makeMockEl("div");
  const mockDoc = {
    body: makeMockEl("body"),
    activeElement: null,
    createElement: (t) => makeMockEl(t),
    addEventListener: () => {},
    removeEventListener: () => {},
  };
  shell.renderEcoMicroBar(host, {
    currentSiteId: "mei",
    registry,
    includeDevLink: true,
    doc: mockDoc,
  });
  const nav = host.children[0].children[0];
  assert.equal(nav.children.length, 8);
  const meiPill = nav.children.find((a) => a.href.includes("/mei-br/"));
  assert.equal(meiPill.getAttribute("aria-current"), "page");
  assert.equal(meiPill.getAttribute("target"), null);

  let selected = null;
  const pal = shell.createCommandPalette({
    items: [
      { id: "das", title: "Calcular DAS MEI", category: "MEI", keywords: ["pgdas"] },
      { id: "sisu", title: "Simulador SISU", category: "Estudantes", keywords: ["enem"] },
    ],
    onSelect: (it) => { selected = it.id; },
    doc: mockDoc,
    win: {},
  });
  pal.open();
  const dialog = mockDoc.body.children[0];
  const input = dialog.children[0].children[0];
  input.value = "das";
  input.dispatch("input");
  assert.equal(pal.getFiltered().length, 1);
  input.dispatch("keydown", { key: "Enter" });
  assert.equal(selected, "das");
  pal.destroy();
}

// 5. qrcode.js, pii-guard.js, decimal-math.js, share-state-core.js
const qr = await import(path.join(jsDir, "qrcode.js"));
const pii = await import(path.join(jsDir, "pii-guard.js"));
const math = await import(path.join(jsDir, "decimal-math.js"));
const shareState = await import(path.join(jsDir, "share-state-core.js"));
{
  const mat = qr.encodeQrMatrix("https://vstiago.github.io/mei-br/#s=abc");
  assert.ok(mat.size >= 21);
  const pathObj = qr.qrMatrixToSvgPath(mat, 4);
  assert.ok(pathObj.pathData.startsWith("M"));

  assert.ok(pii.containsPiiInInput({ cpf: "123.456.789-00" }));
  assert.ok(pii.containsPiiInInput("meu.email@exemplo.com"));
  assert.ok(pii.containsPiiInInput("241012345678"));
  assert.equal(pii.containsPiiInInput({ salario: "2500.00", uf: "SP", dias: 15 }), null);

  assert.equal(math.toCents("1.234,56"), 123456n);
  assert.equal(math.formatBrlFromCents(123456n), "R$ 1.234,56");
  assert.equal(math.divHalfUpBigInt(5n, 2n), 3n);
  assert.equal(math.mulDecimalHalfUp("100.00", "0.285", 2), 2850n);

  assert.throws(() =>
    shareState.buildFragmentShareUrl({
      baseUrl: "https://vstiago.github.io/direitos-br/",
      slug: "rescisao",
      payload: { cpf: "111.222.333-44" },
    }),
  );
  const url = shareState.buildFragmentShareUrl({
    baseUrl: "https://vstiago.github.io/direitos-br/",
    slug: "rescisao",
    payload: { v: 2, f: { salario: "3200.00" } },
    format: "slug_and_s",
  });
  assert.ok(url.includes("#rescisao&s=") && !url.includes("?"));
  const parsed = shareState.parseFragmentShareHash(new URL(url).hash);
  assert.equal(parsed.slug, "rescisao");
  assert.equal(parsed.payload.f.salario, "3200.00");
  assert.equal(shareState.decodeSharePayload("invalid!!!"), null);
}

// 6. share-card.js & report-core.js
const card = await import(path.join(jsDir, "share-card.js"));
const report = await import(path.join(jsDir, "report-core.js"));
{
  const blocked = card.buildSafeCardPayload({
    siteId: "mei",
    title: "CNPJ 12.345.678/0001-90",
  });
  assert.equal(blocked.ok, false);
  const okCard = card.buildSafeCardPayload({
    siteId: "estudante",
    slug: "sisu",
    title: "Nota Ponderada SISU",
    highlights: ["Média final calculada: 712,40 pontos"],
  });
  assert.equal(okCard.ok, true);
  assert.ok(!JSON.stringify(okCard).includes("Zero-PII"));

  const ics = report.buildIcsCalendar({
    calName: "MEI 2027",
    events: [{ uid: "das-jan@ecobr", dateCompact: "20270120", summary: "Vencimento DAS, Janeiro" }],
  });
  assert.ok(ics.includes("BEGIN:VCALENDAR") && ics.includes("SUMMARY:Vencimento DAS\\, Janeiro"));
}

// 7. shared-state-core.js, compare-core.js & webmcp-core.js
const sharedStoreMod = await import(path.join(jsDir, "shared-state-core.js"));
const compareMod = await import(path.join(jsDir, "compare-core.js"));
const webmcpMod = await import(path.join(jsDir, "webmcp-core.js"));
{
  const mem = new Map();
  const store = sharedStoreMod.createSharedStateStore({
    storageKey: "test_shared_v1",
    storage: {
      getItem: (k) => mem.get(k) ?? null,
      setItem: (k, v) => mem.set(k, v),
      removeItem: (k) => mem.delete(k),
    },
    fieldLinks: {
      renda: { label: "Renda", type: "money", controls: ["a-renda", "b-renda"] },
    },
  });
  store.capture("a-renda", "2500.00");
  const prefill = store.computePanelPrefill(["b-renda"]);
  assert.equal(prefill[0].value, "2500.00");

  const snapA = compareMod.createScenarioSnapshot({
    id: "A",
    metrics: [{ key: "das", label: "DAS", value: "80.00", kind: "money", better: "lower" }],
  });
  const snapB = compareMod.createScenarioSnapshot({
    id: "B",
    metrics: [{ key: "das", label: "DAS", value: "60.00", kind: "money", better: "lower" }],
  });
  const cmp = compareMod.compareScenarios(snapA, snapB);
  assert.equal(cmp.rows[0].tone, "good");
  assert.equal(cmp.rows[0].deltaFormatted, "-R$ 20,00");

  const registered = [];
  const mc = {
    registerTool(desc) {
      if (desc.name === "fail_me") throw new Error("boom");
      registered.push(desc);
    },
  };
  const res = webmcpMod.registerWebMcpToolsBatch(
    [
      { name: "fail_me", execute: () => ({ ok: 1 }) },
      { name: "calc_ok", description: "Teste", execute: (inp) => ({ dobra: inp.x * 2 }) },
    ],
    { modelContext: mc, returnEnvelope: true, throwOnPii: false },
  );
  assert.equal(res.registeredCount, 1);
  assert.equal(res.errors.length, 1);
  const piiBlocked = await registered[0].execute({ cpf: "111.222.333-44" });
  assert.equal(piiBlocked.ok, false);
  const okRun = await registered[0].execute({ x: 21 });
  assert.equal(okRun.resultado.dobra, 42);
}

// 8. sw-runtime.js strict cachePrefix enforcement & activation cleanup
{
  const listeners = {};
  const deleted = [];
  const swCode = fs.readFileSync(path.join(jsDir, "sw-runtime.js"), "utf8");
  const swSandbox = {
    self: null,
    URL,
    Request: class Request {},
    Response: { redirect: (u, s) => ({ u, s }), error: () => ({ error: true }) },
    caches: {
      open: async () => ({ put: async () => {}, match: async () => null }),
      keys: async () => [
        "direitos-br-v0.25.0",
        "mei-br-v0.10.0",
        "mei-br-v0.11.0",
        "mei-br-pncp-runtime",
      ],
      delete: async (k) => { deleted.push(k); return true; },
    },
    fetch: async () => ({ ok: true, clone: () => ({}) }),
  };
  swSandbox.self = {
    location: { origin: "https://vstiago.github.io" },
    registration: { scope: "https://vstiago.github.io/mei-br/" },
    addEventListener(ev, fn) { listeners[ev] = fn; },
    skipWaiting: async () => {},
    clients: { claim: async () => {} },
  };
  vm.runInNewContext(swCode, swSandbox);
  assert.throws(() =>
    swSandbox.self.EcoBrSw.registerServiceWorker(swSandbox.self, { cacheName: "bad" }),
  );
  assert.throws(() =>
    swSandbox.self.EcoBrSw.registerServiceWorker(swSandbox.self, {
      cachePrefix: "mei-br-",
      cacheName: "direitos-br-v1",
    }),
  );
  swSandbox.self.EcoBrSw.registerServiceWorker(swSandbox.self, {
    cachePrefix: "mei-br-",
    cacheName: "mei-br-v0.11.0",
    extraKeepCaches: ["mei-br-pncp-runtime"],
    precacheUrls: ["./index.html"],
  });
  let waitPromise = null;
  listeners.activate({ waitUntil(p) { waitPromise = p; } });
  await waitPromise;
  assert.deepEqual(deleted, ["mei-br-v0.10.0"]);

  // v0.1.1 sw-runtime.js regression assertions:
  // Register with explicit bypassPathPrefixes and missing-cache handler for test
  const listeners2 = {};
  const swScope2 = {
    location: { origin: "https://vstiago.github.io" },
    registration: { scope: "https://vstiago.github.io/estudante-br/" },
    addEventListener(ev, fn) { listeners2[ev] = fn; },
    skipWaiting: async () => {},
    clients: { claim: async () => {} },
  };
  const swSandbox2 = {
    self: swScope2,
    URL,
    Request: class Request { constructor(u) { this.url = String(u); } },
    Response: { redirect: (u, s) => ({ u, s }), error: () => ({ error: true }) },
    caches: {
      open: async () => ({ put: async () => {}, match: async () => null }),
      keys: async () => [],
      delete: async () => true,
    },
    fetch: async (req) => {
      if (req && String(req.url || "").includes("broken.js")) return { ok: false, status: 404 };
      return Promise.reject(new Error("offline"));
    },
  };
  vm.runInNewContext(swCode, swSandbox2);
  swScope2.EcoBrSw.registerServiceWorker(swScope2, {
    cachePrefix: "estudante-br-",
    cacheName: "estudante-br-v0.7.1",
    precacheUrls: ["https://vstiago.github.io/estudante-br/broken.js"],
    bypassPathPrefixes: ["/api/", "/mcp"],
    offlineRedirectSingleSlug: true,
  });
  let installPromise = null;
  listeners2.install({ waitUntil(p) { installPromise = p; } });
  await assert.rejects(installPromise, /falha no precache/);

  let navPromise = null;
  listeners2.fetch({
    request: {
      method: "GET",
      mode: "navigate",
      url: "https://vstiago.github.io/estudante-br/sisu/index.html",
    },
    waitUntil() {},
    respondWith(p) { navPromise = p; },
  });
  const redirectResp = await navPromise;
  assert.equal(redirectResp.u, "https://vstiago.github.io/estudante-br/#sisu");
  assert.equal(redirectResp.s, 302);

  let missPromise = null;
  listeners2.fetch({
    request: {
      method: "GET",
      mode: "navigate",
      url: "https://vstiago.github.io/estudante-br/a/b/c",
    },
    waitUntil() {},
    respondWith(p) { missPromise = p; },
  });
  const errResp = await missPromise;
  assert.equal(errResp.error, true);

  let mcpSkip = true;
  listeners2.fetch({
    request: { method: "GET", mode: "cors", url: "https://vstiago.github.io/mcpe/ok.json" },
    waitUntil() {},
    respondWith(p) { mcpSkip = false; Promise.resolve(p).catch(() => {}); },
  });
  assert.equal(mcpSkip, false);

  let exactMcpHandled = false;
  listeners2.fetch({
    request: { method: "GET", mode: "cors", url: "https://vstiago.github.io/estudante-br/mcp" },
    waitUntil() {},
    respondWith() { exactMcpHandled = true; },
  });
  assert.equal(exactMcpHandled, false);
}

// 9. v0.1.1 regressions: prefs, eco-shell, pii-guard, share-card, compare, state, webmcp
{
  // prefs: font reset button active when default ('md') and dark-OS cycle flips to light first
  const storeData = new Map();
  const root = { dataset: {}, setAttribute() {}, removeAttribute() {} };
  const resetAttrs = {};
  const resetCls = new Set();
  const resetBtn = {
    classList: {
      toggle(c, f) { if (f) resetCls.add(c); else resetCls.delete(c); },
      contains(c) { return resetCls.has(c); },
    },
    setAttribute(k, v) { resetAttrs[k] = String(v); },
    addEventListener() {},
    removeEventListener() {},
  };
  const winDark = {
    localStorage: {
      getItem: (k) => storeData.get(k) ?? null,
      setItem: (k, v) => storeData.set(k, String(v)),
      removeItem: (k) => storeData.delete(k),
    },
    matchMedia: () => ({ matches: true, addEventListener() {}, removeEventListener() {} }),
    addEventListener() {},
    removeEventListener() {},
    dispatchEvent() {},
    CustomEvent: class CustomEvent {},
  };
  const pCtrl = prefs.initEcoPrefs({
    cycle: "tri",
    fontResetBtn: resetBtn,
    win: winDark,
    doc: { documentElement: root },
  });
  assert.equal(resetCls.has("is-active"), true);
  assert.equal(resetAttrs["aria-pressed"], "true");
  pCtrl.stepFontScale(1);
  assert.equal(resetCls.has("is-active"), false);
  assert.equal(resetAttrs["aria-pressed"], "false");
  pCtrl.cycleTheme();
  assert.equal(pCtrl.getThemeMode(), "light");
  pCtrl.destroy();

  // eco-shell: Ctrl+K closes open dialog, ARIA combobox/option without button, scrollIntoView
  let scrollCalled = 0;
  const keyListeners = [];
  function makeSpyEl(tag) {
    const attrs = {};
    const ls = {};
    const cls = new Set();
    return {
      tagName: tag.toUpperCase(),
      id: "",
      children: [],
      className: "",
      textContent: "",
      open: false,
      value: "",
      classList: {
        add(c) { cls.add(c); },
        toggle(c, f) { if (f) cls.add(c); else cls.delete(c); },
      },
      setAttribute(k, v) { attrs[k] = String(v); },
      getAttribute(k) { return attrs[k] ?? null; },
      removeAttribute(k) { delete attrs[k]; },
      appendChild(ch) { this.children.push(ch); },
      addEventListener(ev, fn) { (ls[ev] = ls[ev] || []).push(fn); },
      removeEventListener() {},
      dispatch(ev, o) { (ls[ev] || []).forEach((fn) => fn(o || {})); },
      scrollIntoView() { scrollCalled += 1; },
      focus() {},
      remove() {},
    };
  }
  const spyDoc = {
    body: makeSpyEl("body"),
    activeElement: null,
    createElement: (t) => makeSpyEl(t),
    addEventListener(ev, fn) { if (ev === "keydown") keyListeners.push(fn); },
    removeEventListener() {},
  };
  const pal2 = shell.createCommandPalette({
    items: [
      { id: "a", title: "Item A" },
      { id: "b", title: "Item B" },
    ],
    doc: spyDoc,
    win: {},
  });
  pal2.open();
  const dlg = spyDoc.body.children[0];
  const inp = dlg.children[0].children[0];
  const ul = dlg.children[1];
  assert.equal(inp.getAttribute("role"), "combobox");
  assert.equal(inp.getAttribute("aria-expanded"), "true");
  assert.equal(ul.children[0].tagName, "LI");
  assert.equal(ul.children[0].getAttribute("role"), "option");
  inp.dispatch("keydown", { key: "ArrowDown", preventDefault() {} });
  assert.equal(scrollCalled, 1);
  assert.equal(pal2.getActiveIndex(), 1);
  keyListeners.forEach((fn) => fn({ ctrlKey: true, key: "k", target: inp, preventDefault() {} }));
  assert.equal(dlg.open, false);
  assert.equal(inp.getAttribute("aria-expanded"), "false");
  pal2.destroy();

  // pii-guard: numbers, BigInt, UUIDv7, ciptea, extraForbiddenKeys casing, allowedKeys value scan
  assert.ok(pii.containsPiiInInput({ v: 12345678901 }));
  assert.ok(pii.containsPiiInInput({ v: 12345678901n }));
  assert.ok(pii.containsPiiInInput({ chave: "018f4b2c-1234-7000-8000-123456789abc" }));
  assert.ok(pii.containsPiiInInput({ ciptea: "9988" }));
  assert.ok(pii.containsPiiInInput({ foo: "1" }, new Set(), { extraForbiddenKeys: ["FOO"] }));
  assert.equal(
    pii.containsPiiInInput({ texto_rascunho: "Redação limpa sobre educação." }, new Set(), {
      allowedKeys: ["texto_rascunho"],
    }),
    null,
  );
  assert.ok(
    pii.containsPiiInInput({ texto_rascunho: "Meu CPF é 123.456.789-00." }, new Set(), {
      allowedKeys: ["texto_rascunho"],
    }),
  );

  // share-card: opaque #s= payload allowed, competencia PII blocked, canvas error handled
  const validShare = card.buildSafeCardPayload({
    siteId: "direitos",
    title: "Bolsa Família",
    shareUrl: "https://vstiago.github.io/direitos-br/#bolsa-familia&s=abc12345-678xyz",
  });
  assert.equal(validShare.ok, true);
  const blockedComp = card.buildSafeCardPayload({
    siteId: "direitos",
    title: "Bolsa Família",
    competencia: "123.456.789-00",
  });
  assert.equal(blockedComp.ok, false);

  // compare-core: mismatched kinds skipped & scroll wrapper present
  const mA = compareMod.createScenarioSnapshot({
    id: "A",
    metrics: [{ key: "k", label: "K", value: "100.00", kind: "money" }],
  });
  const mB = compareMod.createScenarioSnapshot({
    id: "B",
    metrics: [{ key: "k", label: "K", value: "50", kind: "int" }],
  });
  assert.equal(compareMod.compareScenarios(mA, mB).rows.length, 0);

  // shared-state-core: money min/max enforcement
  const memM = new Map();
  const sMoney = sharedStoreMod.createSharedStateStore({
    storageKey: "test_money_bounds",
    storage: {
      getItem: (k) => memM.get(k) ?? null,
      setItem: (k, v) => memM.set(k, v),
      removeItem: (k) => memM.delete(k),
    },
    fieldLinks: {
      faturamento: { label: "Faturamento", type: "money", controls: ["a-fat", "b-fat"] },
    },
  });
  sMoney.capture("a-fat", "0");
  const numInput = { id: "b-fat", type: "number", min: "1", max: "400000", value: "100" };
  sMoney.applyToDocument({ getElementById: (id) => (id === "b-fat" ? numInput : null) });
  assert.equal(numInput.value, "100");

  // webmcp-core: wrapExecute: false + async registerTool await
  const regAsync = [];
  const asyncMc = {
    async registerTool(desc) {
      await Promise.resolve();
      regAsync.push(desc.name);
    },
  };
  const asyncRes = await webmcpMod.registerWebMcpToolsBatchAsync(
    [{ name: "direct_tool", execute: () => ({ ok: true, resultado: 7 }) }],
    { modelContext: asyncMc, wrapExecute: false },
  );
  assert.equal(asyncRes.registeredCount, 1);
  assert.deepEqual(regAsync, ["direct_tool"]);
}
"""
    proc = subprocess.run(
        [node, "--input-type=module", "-e", script, str(ASSETS_DIR)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"Node behavioral check failed:\n{proc.stderr}\n{proc.stdout}"


def test_wave3_r2_js_regressions() -> None:
    node = shutil.which("node")
    assert node is not None

    script = r"""
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import vm from "node:vm";

const jsDir = process.argv[2];

// 1. pii-guard ignores float coordinates while blocking large integers
const piiMod = await import(pathToFileURL(path.join(jsDir, "pii-guard.js")).href);
assert.equal(
  piiMod.containsPiiInInput({ lat: -23.55051990123, lng: -46.63330800123456 }),
  null,
);
assert.ok(piiMod.containsPiiInInput({ cpf_num: 12345678901 }));

// 2. eco-shell exposes accessible aria-label on listbox and presentation on empty li
function makeEl(tag) {
  const attrs = {};
  const listeners = {};
  const el = {
    tagName: tag.toUpperCase(),
    attributes: attrs,
    children: [],
    className: "",
    style: {},
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return attrs[k] ?? null; },
    removeAttribute(k) { delete attrs[k]; },
    appendChild(c) { el.children.push(c); return c; },
    addEventListener(t, fn) { (listeners[t] ||= []).push(fn); },
    removeEventListener() {},
    replaceChildren(...xs) { el.children = [...xs]; },
    querySelectorAll() { return []; },
    contains() { return false; },
    showModal() { el.open = true; },
    close() { el.open = false; },
    focus() {},
    remove() {},
    set innerHTML(v) { if (!v) el.children = []; },
  };
  return el;
}
const ecoMod = await import(pathToFileURL(path.join(jsDir, "eco-shell.js")).href);
const doc = {
  body: makeEl("body"),
  activeElement: null,
  createElement: (tag) => makeEl(tag),
  addEventListener() {},
  removeEventListener() {},
};
const pal = ecoMod.createCommandPalette({ items: [], doc, win: { document: doc } });
pal.open();
const dialog = doc.body.children.find((c) => c.tagName === "DIALOG");
const list = dialog.children.find((c) => c.tagName === "UL");
assert.equal(list.getAttribute("aria-label"), "Resultados da busca");
assert.equal(list.children.length, 1);
assert.equal(list.children[0].getAttribute("role"), "presentation");
pal.destroy();

// 3. sw-runtime: bypass normalization, sync waitUntil on SWR cache hit, index.html regex
const swCode = fs.readFileSync(path.join(jsDir, "sw-runtime.js"), "utf8");
const store = new Map([
  ["https://app.test/app.js", { ok: true, status: 200, clone() { return { ...this }; } }],
  ["https://app.test/sub/", { ok: true, status: 200, clone() { return { ...this }; } }],
]);
let putCount = 0;
let fetchFail = false;
const swListeners = {};
class FakeReq { constructor(u) { this.url = String(u); } }
const FakeResp = {
  redirect(u, status) { return { status, location: String(u) }; },
  error() { return { status: 0, type: "error" }; },
};
const ctx = {
  URL,
  Request: FakeReq,
  Response: FakeResp,
  caches: {
    async open() {
      return {
        async match(r) { return store.get(typeof r === "string" ? r : r.url) || null; },
        async put(r, v) { putCount += 1; store.set(typeof r === "string" ? r : r.url, v); },
      };
    },
    async match(r) { return store.get(typeof r === "string" ? r : r.url) || null; },
    async keys() { return []; },
  },
  async fetch(r) {
    if (fetchFail) throw new Error("offline");
    return {
      ok: true,
      status: 200,
      type: "basic",
      clone() { return { ok: true, status: 200, type: "basic", clone: this.clone }; },
    };
  },
  self: {
    location: { origin: "https://app.test", href: "https://app.test/" },
    registration: { scope: "https://app.test/" },
    skipWaiting: async () => {},
    clients: { claim: async () => {} },
    addEventListener(t, fn) { swListeners[t] = fn; },
  },
};
vm.createContext(ctx);
vm.runInContext(swCode, ctx);
ctx.self.EcoBrSw.registerServiceWorker(ctx.self, {
  cachePrefix: "app-teste-",
  cacheName: "app-teste-v1",
  precacheUrls: ["./", "./index.html"],
  bypassPathPrefixes: ["manifest.webmanifest"],
  offlineRedirectSingleSlug: true,
});

// Bypass path missing leading slash should not trigger respondWith
let bypassCalled = false;
swListeners.fetch({
  request: { method: "GET", url: "https://app.test/manifest.webmanifest" },
  respondWith() { bypassCalled = true; },
  waitUntil() {},
});
assert.equal(bypassCalled, false);

// SWR cache hit must register waitUntil BEFORE respondWith resolves
let respSettled = false;
let waitUntilCount = 0;
const waitPromises = [];
let respPromise = null;
swListeners.fetch({
  request: { method: "GET", mode: "cors", url: "https://app.test/app.js" },
  respondWith(p) {
    respPromise = Promise.resolve(p).finally(() => { respSettled = true; });
  },
  waitUntil(p) {
    assert.equal(respSettled, false, "waitUntil chamado após respondWith finalizar");
    waitUntilCount += 1;
    waitPromises.push(Promise.resolve(p));
  },
});
await respPromise;
await Promise.all(waitPromises);
assert.equal(waitUntilCount, 1);
assert.equal(putCount, 1);

// Case-insensitive /(?:^|\/)index\.html$/i strips INDEX.HTML but not badindex.html
fetchFail = true;
let navResp = null;
swListeners.fetch({
  request: { method: "GET", mode: "navigate", url: "https://app.test/sub/INDEX.HTML" },
  respondWith(p) { navResp = p; },
  waitUntil() {},
});
const fallback = await navResp;
assert.equal(fallback.status, 302);
assert.ok(fallback.location.endsWith("#sub"), `Unexpected fallback: ${fallback.location}`);

let badResp = null;
swListeners.fetch({
  request: { method: "GET", mode: "navigate", url: "https://app.test/badindex.html" },
  respondWith(p) { badResp = p; },
  waitUntil() {},
});
const badFallback = await badResp;
assert.equal(badFallback.type, "error");
"""
    proc = subprocess.run(
        [node, "--input-type=module", "-", str(JS_DIR)],
        input=script,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"


def test_wave3_r3_js_regressions() -> None:
    node = shutil.which("node")
    assert node is not None

    script = r"""
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import vm from "node:vm";

const jsDir = process.argv[2];

// 1. share-card strips valid opaque #...&s= tokens while blocking query/formatted/numeric/UUID PII
const scMod = await import(pathToFileURL(path.join(jsDir, "share-card.js")).href);
const base = { siteId: "estudante", slug: "sisu", title: "SISU 2026" };
assert.equal(
  scMod.buildSafeCardPayload({
    ...base,
    shareUrl: "https://vstiago.github.io/estudante-br/#sisu&s=eyJ2IjoxfQ-12345678901-ab",
  }).ok,
  true,
);
for (const badUrl of [
  "https://vstiago.github.io/estudante-br/?foo=1&s=12345678900",
  "https://vstiago.github.io/estudante-br/?foo=1&s=joao@email.com",
  "https://vstiago.github.io/estudante-br/#sisu&s=123.456.789-00",
  "https://vstiago.github.io/estudante-br/#sisu&s=joao@email.com",
  "https://vstiago.github.io/estudante-br/#sisu&s=12.345.678/0001-99",
  "https://vstiago.github.io/estudante-br/#s=12345678900",
  "https://vstiago.github.io/estudante-br/#s=550e8400-e29b-41d4-a716-446655440000",
]) {
  assert.equal(
    scMod.buildSafeCardPayload({ ...base, shareUrl: badUrl }).ok,
    false,
    `Esperado bloqueio de PII para URL: ${badUrl}`,
  );
}

// 2. pii-guard detectPII ignores numeric floats & stringified coordinates, keeps CPF.12345678901
const piiMod = await import(pathToFileURL(path.join(jsDir, "pii-guard.js")).href);
assert.deepEqual(piiMod.detectPII(-23.55051990123), []);
assert.equal(
  piiMod.containsPiiInInput({ lat: "-23.55051990123", lng: "-46.63330800123456" }),
  null,
);
assert.ok(piiMod.containsPiiValue("CPF.12345678901"));

// 3. sw-runtime matchesBypassPrefix handles leading "./"
const swCode = fs.readFileSync(path.join(jsDir, "sw-runtime.js"), "utf8");
const listeners = {};
const ctx = {
  URL,
  caches: {
    async open() { return {}; },
    async match() { return null; },
    async keys() { return []; },
  },
  self: {
    location: { origin: "https://app.test", href: "https://app.test/" },
    registration: { scope: "https://app.test/" },
    skipWaiting: async () => {},
    clients: { claim: async () => {} },
    addEventListener(t, fn) { listeners[t] = fn; },
  },
};
vm.createContext(ctx);
vm.runInContext(swCode, ctx);
ctx.self.EcoBrSw.registerServiceWorker(ctx.self, {
  cachePrefix: "app-teste-",
  cacheName: "app-teste-v1",
  bypassPathPrefixes: ["./manifest.webmanifest"],
});
let bypassResponded = false;
listeners.fetch({
  request: { method: "GET", url: "https://app.test/manifest.webmanifest" },
  respondWith() { bypassResponded = true; },
  waitUntil() {},
});
assert.equal(bypassResponded, false);
"""
    proc = subprocess.run(
        [node, "--input-type=module", "-", str(JS_DIR)],
        input=script,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"


def test_v020_ui_and_share_card_regressions() -> None:
    node = shutil.which("node")
    assert node is not None

    script = r"""
import assert from "node:assert/strict";
import path from "node:path";
import { pathToFileURL } from "node:url";

const jsDir = process.argv[2];
const shell = await import(pathToFileURL(path.join(jsDir, "eco-shell.js")).href);
const report = await import(pathToFileURL(path.join(jsDir, "report-core.js")).href);
const card = await import(pathToFileURL(path.join(jsDir, "share-card.js")).href);

// 1. renderEcoMicroBar highlights Dev & MCP when currentSiteId === "dev"
function makeEl(tag) {
  const listeners = {};
  const attrs = new Map();
  return {
    tagName: String(tag).toUpperCase(),
    children: [],
    className: "",
    textContent: "",
    hidden: false,
    value: "",
    href: "",
    focused: false,
    classList: {
      add(c) { this._c = (this._c || new Set()).add(c); },
      contains(c) { return Boolean(this._c?.has(c)); },
    },
    setAttribute(k, v) { attrs.set(k, String(v)); },
    getAttribute(k) { return attrs.get(k) ?? null; },
    appendChild(ch) { this.children.push(ch); return ch; },
    addEventListener(ev, fn) { (listeners[ev] ||= []).push(fn); },
    removeEventListener(ev, fn) { listeners[ev] = (listeners[ev] || []).filter((f) => f !== fn); },
    dispatch(ev, payload = {}) {
      for (const fn of listeners[ev] || []) fn({ preventDefault() {}, ...payload });
    },
    focus() { this.focused = true; },
    closest() { return null; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
  };
}

const mockDoc = {
  createElement: makeEl,
  addEventListener(ev, fn) { (this._l ||= {})[ev] = fn; },
  removeEventListener() {},
};
const host = makeEl("div");
shell.renderEcoMicroBar(host, {
  currentSiteId: "dev",
  includeDevLink: true,
  registry: { sites: [{ id: "portal", navLabel: "Início", url: "https://vstiago.github.io/" }] },
  doc: mockDoc,
});
const nav = host.children[0].children[0];
assert.equal(nav.children.length, 2);
assert.equal(nav.children[1].textContent, "Dev & MCP");
assert.equal(nav.children[1].getAttribute("aria-current"), "page");

// 2. formatShortcutLabel & bindHubSearchShortcuts
assert.equal(shell.formatShortcutLabel({ navigator: { platform: "Linux x86_64" } }), "Ctrl+K");
assert.equal(shell.formatShortcutLabel({ navigator: { platform: "MacIntel" } }), "⌘K");
const input = makeEl("input");
const clearBtn = makeEl("button");
let cleared = 0;
const bound = shell.bindHubSearchShortcuts(input, {
  clearBtn,
  onClear: () => { cleared += 1; },
  doc: mockDoc,
});
assert.equal(clearBtn.hidden, true);
input.value = "sisu";
input.dispatch("input");
assert.equal(clearBtn.hidden, false);
input.dispatch("keydown", { key: "Escape" });
assert.equal(input.value, "");
assert.equal(clearBtn.hidden, true);
assert.equal(cleared, 1);
bound.destroy();

// 3. report-core extractResultLines: Label: Value, .offer-item, skip boilerplate & header
const makeNode = (
  cls,
  text,
  { children = {}, attrs = {}, tag = "DIV", inHeader = false, inSkip = false } = {},
) => ({
  tagName: tag,
  textContent: text,
  classList: { contains: (c) => cls.split(/\s+/).includes(c) },
  getAttribute: (k) => attrs[k] ?? null,
  closest(sel) {
    if (sel === ".sheet-header" && inHeader) return {};
    if (sel === '[data-share-skip="true"]' && inSkip) return {};
    return null;
  },
  querySelector(sel) {
    for (const part of sel.split(",").map((s) => s.trim())) {
      if (children[part]) return children[part];
    }
    return null;
  },
  querySelectorAll(sel) {
    if (sel === ".badge" && children._badges) return children._badges;
    return [];
  },
});
const mockResult = {
  textContent: "fallback",
  querySelectorAll() {
    return [
      makeNode("", "Cabeçalho", { inHeader: true, tag: "H3" }),
      makeNode("kpi-box", "PrivacidadeSem cadastro", {
        children: {
          ".kpi-label": { textContent: "Privacidade" },
          ".kpi-val": { textContent: "Sem cadastro" },
        },
      }),
      makeNode("kpi-box", "Renda per capitaR$ 500,00", {
        children: {
          ".kpi-label": { textContent: "Renda per capita" },
          ".kpi-val": { textContent: "R$ 500,00" },
        },
      }),
      makeNode("offer-item", "Informática SP", {
        children: {
          "h4": { textContent: "Técnico em Informática" },
          ".offer-meta": { textContent: "ETEC São Paulo · SP" },
          _badges: [{ textContent: "Estadual" }, { textContent: "1200h" }],
        },
      }),
      makeNode("kpi-box", "Ignorar", { inSkip: true }),
    ];
  },
};
const lines = report.extractResultLines(mockResult, {
  includeHeader: false,
  skipBoilerplate: true,
});
assert.deepEqual(lines, [
  "Renda per capita: R$ 500,00",
  "Técnico em Informática — ETEC São Paulo · SP (Estadual · 1200h)",
]);

// 4. share-card supports subtitle, compact competencia, word-safe wrapping & boilerplate filtering
const built = card.buildSafeCardPayload({
  siteId: "direitos",
  slug: "rescisao",
  title: "Rescisão CLT",
  subtitle: "Dispensa sem justa causa · 24 meses",
  competencia: "26/Out/2026+ (Vigente — Dec. 13.120 + ANAC 813 + MED 2.0)",
  highlights: [
    "Privacidade: Sem cadastro",
    "Total estimado: R$ 8.420,50",
  ],
  legalBasis: "CLT arts. 477 e 487; Lei nº 12.506/2011.",
});
assert.equal(built.ok, true);
assert.equal(built.payload.subtitle, "Dispensa sem justa causa · 24 meses");
assert.equal(built.payload.competencia, "26/Out/2026+");
assert.deepEqual(built.payload.highlights, ["Total estimado: R$ 8.420,50"]);
assert.equal(built.payload.routeLabel, "vstiago.github.io/direitos-br/rescisao/");
"""
    proc = subprocess.run(
        [node, "--input-type=module", "-", str(JS_DIR)],
        input=script,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"


def test_report_core_ics_rfc5545_extensions() -> None:
    node = shutil.which("node")
    assert node is not None

    script = r"""
import assert from "node:assert/strict";
import path from "node:path";
import { pathToFileURL } from "node:url";

const jsDir = process.argv[2];
const report = await import(pathToFileURL(path.join(jsDir, "report-core.js")).href);
const enc = new TextEncoder();

// 1. Default output remains byte-for-byte backwards-compatible
const defaultIcs = report.buildIcsCalendar({
  events: [
    {
      uid: "ev-1@ecobr",
      dateCompact: "20270120",
      dateEndCompact: "20270121",
      summary: "Vencimento DAS, Janeiro; MEI",
      description: "Linha 1\nLinha 2\\fim",
    },
  ],
});
assert.equal(
  defaultIcs,
  [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//Ecossistema Aberto BR//Agenda Offline//PT",
    "CALSCALE:GREGORIAN",
    "METHOD:PUBLISH",
    "X-WR-CALNAME:Agenda Cívica",
    "BEGIN:VEVENT",
    "UID:ev-1@ecobr",
    "DTSTAMP:20261215T000000Z",
    "DTSTART;VALUE=DATE:20270120",
    "DTEND;VALUE=DATE:20270121",
    "SUMMARY:Vencimento DAS\\, Janeiro\\; MEI",
    "DESCRIPTION:Linha 1\\nLinha 2\\\\fim",
    "END:VEVENT",
    "END:VCALENDAR",
    "",
  ].join("\r\n"),
);

// 2. escapeIcsText default vs escapeNewlines: false (including lone CR)
assert.equal(report.escapeIcsText("A\r\nB\nC\rD,E;F\\G"), "A\\nB\\nC\\nD\\,E\\;F\\\\G");
assert.equal(
  report.escapeIcsText("A\r\nB\nC\rD,E;F\\G", { escapeNewlines: false }),
  "A B C D\\,E\\;F\\\\G",
);

// 3. calName: null/"" and includeMethod: false, plus RRULE, CATEGORIES, STATUS, extraLines, VALARM
const fullIcs = report.buildIcsCalendar({
  calName: null,
  includeMethod: false,
  escapeNewlines: false,
  events: [
    {
      uid: "das-rec@ecobr",
      dateCompact: "20270120\r\nX-BAD:1",
      rrule: "FREQ=MONTHLY;BYMONTHDAY=20\r\nSUMMARY:EVIL",
      summary: "DAS Mensal",
      description: "Primeira linha\r\nSegunda linha",
      categories: "MEI,Tributos;2027",
      status: "CONFIRMED\nX-INJ:2",
      extraLines: ["", "   ", "\r\n", "TRANSP:TRANSPARENT\r\nLOCATION:NA"],
      alarms: [
        { trigger: "-P3D\r\nBAD:1", description: "Faltam 3 dias\nconferir guia" },
        { trigger: "-P1D", action: "DISPLAY\r\n", description: "Vence amanhã" },
        { trigger: "\r\n", description: "Ignorar trigger vazio" },
        { trigger: "-P2D", description: "" },
        { trigger: "", description: "Ignorar sem trigger" },
      ],
    },
  ],
});
assert.ok(!fullIcs.includes("METHOD:PUBLISH"));
assert.ok(!fullIcs.includes("X-WR-CALNAME:"));
assert.ok(fullIcs.includes("DTSTART;VALUE=DATE:20270120X-BAD:1\r\n"));
assert.ok(fullIcs.includes("RRULE:FREQ=MONTHLY;BYMONTHDAY=20SUMMARY:EVIL\r\n"));
assert.ok(fullIcs.includes("DESCRIPTION:Primeira linha Segunda linha\r\n"));
assert.ok(fullIcs.includes("CATEGORIES:MEI,Tributos\\;2027\r\n"));
assert.ok(fullIcs.includes("STATUS:CONFIRMEDX-INJ:2\r\n"));
assert.ok(fullIcs.includes("TRANSP:TRANSPARENTLOCATION:NA\r\n"));
assert.ok(!fullIcs.includes("\r\nSUMMARY:EVIL"));
assert.ok(!fullIcs.includes("\r\nX-BAD:1"));
assert.ok(!fullIcs.includes("\r\nX-INJ:2"));
assert.ok(!fullIcs.includes("\r\nBAD:1"));
assert.ok(!fullIcs.includes("\r\nLOCATION:NA"));
assert.equal((fullIcs.match(/BEGIN:VALARM/g) || []).length, 2);
assert.ok(
  fullIcs.includes(
    [
      "BEGIN:VALARM",
      "TRIGGER:-P3DBAD:1",
      "ACTION:DISPLAY",
      "DESCRIPTION:Faltam 3 dias conferir guia",
      "END:VALARM",
    ].join("\r\n"),
  ),
);
assert.ok(
  fullIcs.includes(
    [
      "BEGIN:VALARM",
      "TRIGGER:-P1D",
      "ACTION:DISPLAY",
      "DESCRIPTION:Vence amanhã",
      "END:VALARM",
    ].join("\r\n"),
  ),
);

const emptyCalNameIcs = report.buildIcsCalendar({ calName: "" });
assert.ok(!emptyCalNameIcs.includes("X-WR-CALNAME:"));

// 3b. CATEGORIES array, whitespace-trimmed string, and empty/whitespace omission
const catCasesIcs = report.buildIcsCalendar({
  events: [
    {
      uid: "cat-arr@ecobr",
      dateCompact: "20270201",
      summary: "Array",
      categories: ["MEI, ME", "Tributos;2027", "  "],
    },
    {
      uid: "cat-trim@ecobr",
      dateCompact: "20270202",
      summary: "Trim",
      categories: " MEI , , Tributos ",
    },
    {
      uid: "cat-empty-str@ecobr",
      dateCompact: "20270203",
      summary: "EmptyStr",
      categories: "  ,  ",
    },
    {
      uid: "cat-empty-arr@ecobr",
      dateCompact: "20270204",
      summary: "EmptyArr",
      categories: ["", "   "],
    },
  ],
});
assert.ok(catCasesIcs.includes("CATEGORIES:MEI\\, ME,Tributos\\;2027\r\n"));
assert.ok(catCasesIcs.includes("CATEGORIES:MEI,Tributos\r\n"));
assert.equal((catCasesIcs.match(/^CATEGORIES:/gm) || []).length, 2);

// 4. UTF-8 multibyte foldIcsLine (PT-BR accented characters + 4-byte emoji) and maxOctets guard
assert.equal(report.foldIcsLine(""), "");
assert.throws(() => report.foldIcsLine("abc", 1), RangeError);
assert.throws(() => report.foldIcsLine("abc", 0), RangeError);
assert.throws(() => report.foldIcsLine("abc", NaN), RangeError);

const sample =
  "DESCRIPTION:Atenção à renovação do LME/CEAF em saúde pública 🩺📋 " +
  "com verificação completa de documentos!";
const folded = report.foldIcsLine(sample, 75);
const physicalLines = folded.split("\r\n");
assert.ok(physicalLines.length >= 2);
for (let i = 0; i < physicalLines.length; i += 1) {
  const line = physicalLines[i];
  assert.ok(
    enc.encode(line).length <= 75,
    `Linha ${i} excedeu 75 octetos: ${enc.encode(line).length} (${line})`,
  );
  if (i > 0) assert.ok(line.startsWith(" "), `Linha ${i} sem espaço inicial`);
}
// Unfolding reconstructs exact Unicode string with intact accents and emojis
const unfolded = physicalLines.map((l, i) => (i === 0 ? l : l.slice(1))).join("");
assert.equal(unfolded, sample);

// Small octet boundary with emoji never splits surrogate pair or loops infinitely
const emojiFolded = report.foldIcsLine("a😀bçc", 4);
const emojiLines = emojiFolded.split("\r\n");
assert.equal(emojiLines.map((l, i) => (i === 0 ? l : l.slice(1))).join(""), "a😀bçc");
assert.ok(!emojiFolded.includes("\uFFFD"));

const emojiFive = report.foldIcsLine("a😀bçc", 5);
for (const line of emojiFive.split("\r\n")) {
  assert.ok(enc.encode(line).length <= 5, `Linha > 5 octetos: ${line}`);
}
assert.equal(emojiFive.split("\r\n").map((l, i) => (i === 0 ? l : l.slice(1))).join(""), "a😀bçc");

// 5. buildIcsCalendar with foldLines: true folds every physical line <= 75 UTF-8 octets
const foldedCal = report.buildIcsCalendar({
  foldLines: true,
  events: [
    {
      uid: "lme-1@saude-br",
      dateCompact: "20270315",
      summary: "Ação de renovação e conferência obrigatória no CEAF — aviso preventivo 🩺",
      description:
        "Lembrete administrativo anônimo: verificação de documentação e prazos de renovação " +
        "da autorização em saúde pública 🩺📋 sem dados pessoais.",
    },
  ],
});
assert.ok(foldedCal.endsWith("\r\n"));
for (const line of foldedCal.slice(0, -2).split("\r\n")) {
  assert.ok(enc.encode(line).length <= 75, `Linha ICS > 75 octetos: ${line}`);
}

// 6. Exported cleanText & wrapCanvasText
assert.equal(report.cleanText("  Olá \n\t  mundo  "), "Olá mundo");
const fakeCtx = { measureText: (s) => ({ width: String(s).length * 10 }) };
assert.deepEqual(report.wrapCanvasText(fakeCtx, "um dois tres quatro cinco", 100, 2), [
  "um dois",
  "tres...",
]);
assert.deepEqual(report.wrapCanvasText(fakeCtx, "   ", 100, 2), []);
assert.deepEqual(report.wrapCanvasText(fakeCtx, "um dois", 100, 0), []);

// 7. CRLF edge cases in ICS fields & direct foldIcsLine
assert.equal(report.foldIcsLine("SUMMARY:Ok\r\nX-EVIL:1"), "SUMMARY:OkX-EVIL:1");
const crlfEdgeIcs = report.buildIcsCalendar({
  prodId: "-//Teste//\r\nX-BAD:1",
  calName: "\r\n   \n",
  dtStamp: "20261215T000000Z\r\nX-DT:1",
  events: [
    {
      uid: "skip-date@ecobr",
      dateCompact: "\r\n  ",
      summary: "Ignorado",
    },
    {
      uid: "edge@ecobr\r\nX-UID:1",
      dateCompact: "20270601",
      dateEndCompact: "\r\n ",
      dtStamp: "\r\n",
      summary: "Evento válido",
      alarms: [
        { trigger: "-P1D", description: "\r\n  ", action: "DISPLAY" },
        { trigger: "-P2D", description: "Alerta ok", action: "\r\n" },
        { trigger: "-P3D", description: "Linha 1\r\nLinha 2", action: "AUDIO\r\nX-ACT:1" },
      ],
    },
  ],
});
assert.ok(!crlfEdgeIcs.includes("X-WR-CALNAME:"));
assert.ok(!crlfEdgeIcs.includes("skip-date@ecobr"));
assert.ok(!crlfEdgeIcs.includes("\r\nX-BAD:1"));
assert.ok(!crlfEdgeIcs.includes("\r\nX-DT:1"));
assert.ok(!crlfEdgeIcs.includes("\r\nX-UID:1"));
assert.ok(!crlfEdgeIcs.includes("\r\nX-ACT:1"));
assert.ok(crlfEdgeIcs.includes("DTSTAMP:20261215T000000ZX-DT:1\r\n"));
assert.ok(!crlfEdgeIcs.includes("DTEND;VALUE=DATE:"));
assert.ok(crlfEdgeIcs.includes("ACTION:DISPLAY\r\nDESCRIPTION:Alerta ok\r\n"));
assert.ok(crlfEdgeIcs.includes("ACTION:AUDIOX-ACT:1\r\nDESCRIPTION:Linha 1\\nLinha 2\r\n"));

// 8. Configurable maxParams / maxResults and titleSelector / legalSelector
const customSummary = report.buildPlainTextSummary({
  title: "Teste",
  paramsLines: [
    { label: "A", value: 1 },
    { label: "B", value: 2 },
    { label: "C", value: 3 },
  ],
  resultLines: ["R1", "R2", "R3"],
  maxParams: 2,
  maxResults: 1,
});
assert.ok(customSummary.includes("- A: 1"));
assert.ok(customSummary.includes("- B: 2"));
assert.ok(!customSummary.includes("- C: 3"));
assert.ok(customSummary.includes("• R1"));
assert.ok(!customSummary.includes("• R2"));

const fakeResultEl = {
  querySelector(sel) {
    if (sel === ".sheet-header h2") return { textContent: "Título da Ficha" };
    if (sel === ".program-legal") return { textContent: "Base legal Lei 123" };
    return null;
  },
  querySelectorAll() {
    return [{ tagName: "P", textContent: "Resultado principal", getAttribute: () => null }];
  },
  textContent: "fallback",
};
assert.deepEqual(
  report.extractResultLines(fakeResultEl, {
    titleSelector: ".sheet-header h2",
    legalSelector: ".program-legal",
  }),
  ["Título da Ficha", "Resultado principal", "Base legal Lei 123"],
);
"""
    proc = subprocess.run(
        [node, "--input-type=module", "-", str(JS_DIR)],
        input=script,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"


def test_catalog_loader_js() -> None:
    node = shutil.which("node")
    assert node is not None
    script = r"""
import assert from "node:assert/strict";
import path from "node:path";
import { pathToFileURL } from "node:url";
import zlib from "node:zlib";

const jsDir = process.argv[2];
const mod = await import(pathToFileURL(path.join(jsDir, "catalog-loader.js")).href);

// 1. Valid URLs
assert.equal(mod.validateSafeDataBaseUrl("./data/zarc/"), "./data/zarc");
assert.equal(mod.validateSafeDataBaseUrl("./data/zarc/", { trailingSlash: true }), "./data/zarc/");
assert.equal(
  mod.validateSafeDataBaseUrl("https://vstiago.github.io/saude-br/data"),
  "https://vstiago.github.io/saude-br/data",
);
assert.equal(mod.validateSafeDataBaseUrl("/saude-br/data"), "/saude-br/data");

// 2. Adversarial URLs blocked
const badUrls = [
  "",
  "   ",
  " http://example.com",
  "http://evil.example/data",
  "//evil.example/data",
  ".//data",
  "./data/../secret",
  "./data/%2e%2e/secret",
  "./data/%252e%252e/secret",
  "./data\\secret",
  "./data?foo=1",
  "./data#frag",
  "./data\n/x",
  "https://user:pass@example.com/data",
  "https://example.com:0443/data",
  "javascript:alert(1)",
  "./%2525252525252e",
];
for (const bad of badUrls) {
  assert.throws(() => mod.validateSafeDataBaseUrl(bad), `Deveria rejeitar URL: ${bad}`);
}

// 3. Same-origin HTTP allowed when location.origin matches
globalThis.location = { origin: "http://127.0.0.1:8080" };
assert.equal(
  mod.validateSafeDataBaseUrl("http://127.0.0.1:8080/data"),
  "http://127.0.0.1:8080/data",
);
assert.throws(() => mod.validateSafeDataBaseUrl("http://other.local:8080/data"));
delete globalThis.location;

// 4. Valid gzip + SHA-256 round-trip
const payloadObj = { ok: true, municipio: "São Paulo", itens: [1, 2, 3] };
const gzBytes = new Uint8Array(zlib.gzipSync(Buffer.from(JSON.stringify(payloadObj), "utf-8")));
const gzSha = await mod.sha256Hex(gzBytes);
const parsed = await mod.verifyAndGunzipJson(gzBytes, {
  expectedSha256: gzSha,
  expectedSizeBytes: gzBytes.byteLength,
  label: "catalogo-teste",
});
assert.deepEqual(parsed, payloadObj);

// 5. Tampered bytes rejected BEFORE decompression (even with non-gzip header)
const fakeTampered = new Uint8Array([0x00, 0x01, 0x02, 0x03]);
await assert.rejects(
  () => mod.verifyAndGunzipJson(fakeTampered, { expectedSha256: gzSha, label: "tampered" }),
  /SHA-256 divergente/,
);

// 6. Wrong size rejected before SHA-256 mismatch
await assert.rejects(
  () =>
    mod.verifyAndGunzipJson(gzBytes, {
      expectedSha256: gzSha,
      expectedSizeBytes: gzBytes.byteLength + 1,
      label: "bad-size",
    }),
  /Tamanho divergente/,
);

// 7. Missing/invalid SHA-256 rejected
await assert.rejects(
  () => mod.verifyAndGunzipJson(gzBytes, { expectedSha256: "abc", label: "bad-sha" }),
  /SHA-256 esperado inválido/,
);

// 8. Non-gzip input with matching SHA-256 rejected when gzip=true
const plainBytes = new Uint8Array(Buffer.from('{"ok":true}', "utf-8"));
const plainSha = await mod.sha256Hex(plainBytes);
await assert.rejects(
  () => mod.verifyAndGunzipJson(plainBytes, { expectedSha256: plainSha, label: "not-gz" }),
  /não é um arquivo gzip válido/,
);

// 9. Gzip bomb rejected via maxDecompressedBytes
const bigGz = new Uint8Array(zlib.gzipSync(Buffer.alloc(200_000, 65)));
const bigSha = await mod.sha256Hex(bigGz);
await assert.rejects(
  () =>
    mod.verifyAndGunzipJson(bigGz, {
      expectedSha256: bigSha,
      maxDecompressedBytes: 4096,
      label: "bomb",
    }),
  /excedeu limite seguro/,
);

// 10. Cache API hit, stale-cache single retry with no-store, write-after-verify, gzip=false
const store = new Map();
globalThis.caches = {
  async open(name) {
    if (!store.has(name)) store.set(name, new Map());
    const bucket = store.get(name);
    return {
      async match(key) {
        const entry = bucket.get(key);
        return entry ? entry.clone() : undefined;
      },
      async put(key, resp) {
        bucket.set(key, resp);
      },
    };
  },
};

const fetchCalls = [];
const fakeFetch = async (url, init) => {
  fetchCalls.push({ url, cache: init?.cache ?? null });
  return new Response(gzBytes, { status: 200 });
};

// Seed stale corrupt cache entry
await mod.writeVerifiedCacheBytes("https://example.com/cat.json.gz", "test-cache", fakeTampered);
const fetched1 = await mod.fetchVerifyAndCacheJson("https://example.com/cat.json.gz", {
  cacheName: "test-cache",
  expectedSha256: gzSha,
  expectedSizeBytes: gzBytes.byteLength,
  label: "cat",
  validator: (d) => assert.equal(d.ok, true),
  fetchImpl: fakeFetch,
});
assert.deepEqual(fetched1, payloadObj);
assert.equal(fetchCalls.length, 1);
assert.equal(fetchCalls[0].cache, "no-store");

// Second call hits verified cache without hitting network
const fetched2 = await mod.fetchVerifyAndCacheJson("https://example.com/cat.json.gz", {
  cacheName: "test-cache",
  expectedSha256: gzSha,
  expectedSizeBytes: gzBytes.byteLength,
  label: "cat",
  fetchImpl: fakeFetch,
});
assert.deepEqual(fetched2, payloadObj);
assert.equal(fetchCalls.length, 1);

// gzip: false path
const fetchedPlain = await mod.fetchVerifyAndCacheJson("https://example.com/plain.json", {
  expectedSha256: plainSha,
  gzip: false,
  fetchImpl: async () => new Response(plainBytes, { status: 200 }),
});
assert.deepEqual(fetchedPlain, { ok: true });

// 11. readCachedBytes ignores non-OK cached Response (e.g. 404/500)
const errBucket = store.get("test-cache");
errBucket.set("https://example.com/err.json", new Response("not found", { status: 404 }));
assert.equal(await mod.readCachedBytes("https://example.com/err.json", "test-cache"), null);

// 12. Streaming pre-hash maxRawBytes rejection cancels reader without retrying
let cancelled = false;
let streamCalls = 0;
await assert.rejects(
  () =>
    mod.fetchVerifyAndCacheJson("https://example.com/big.json", {
      expectedSha256: plainSha,
      maxRawBytes: 32,
      gzip: false,
      label: "big-stream",
      fetchImpl: async () => {
        streamCalls += 1;
        const oversizedStream = new ReadableStream({
          start(controller) {
            controller.enqueue(new Uint8Array(64));
            controller.enqueue(new Uint8Array(64));
            controller.close();
          },
          cancel() {
            cancelled = true;
          },
        });
        return new Response(oversizedStream, { status: 200 });
      },
    }),
  /excedeu limite seguro/,
);
assert.equal(cancelled, true);
assert.equal(streamCalls, 1);

// 13. Fallback null resp.body still enforces maxRawBytes
await assert.rejects(
  () =>
    mod.fetchVerifyAndCacheJson("https://example.com/big-mock.json", {
      expectedSha256: plainSha,
      maxRawBytes: 4,
      gzip: false,
      label: "big-mock",
      fetchImpl: async () => ({
        ok: true,
        status: 200,
        headers: new Headers(),
        body: null,
        arrayBuffer: async () => new ArrayBuffer(10),
      }),
    }),
  /excedeu limite seguro/,
);

// 14. Deterministic HTTP 404 on cache miss does NOT retry twice
let miss404Calls = 0;
await assert.rejects(
  () =>
    mod.fetchVerifyAndCacheJson("https://example.com/missing.json", {
      expectedSha256: plainSha,
      gzip: false,
      label: "missing",
      fetchImpl: async () => {
        miss404Calls += 1;
        return new Response("nope", { status: 404 });
      },
    }),
  /HTTP 404/,
);
assert.equal(miss404Calls, 1);

// 15. HTTP 503 on cache miss retries once with cache: "no-store"
const calls503 = [];
const okAfter503 = await mod.fetchVerifyAndCacheJson("https://example.com/flaky.json", {
  expectedSha256: plainSha,
  gzip: false,
  label: "flaky",
  fetchImpl: async (_url, init) => {
    calls503.push(init?.cache ?? null);
    if (calls503.length === 1) return new Response("err", { status: 503 });
    return new Response(plainBytes, { status: 200 });
  },
});
assert.deepEqual(okAfter503, { ok: true });
assert.deepEqual(calls503, [null, "no-store"]);

// 16. initialFetchCache is forwarded on first fetch attempt
const initCaches = [];
const fetchedNoStore = await mod.fetchVerifyAndCacheJson("https://example.com/fresh.json", {
  expectedSha256: plainSha,
  gzip: false,
  initialFetchCache: "no-store",
  fetchImpl: async (_url, init) => {
    initCaches.push(init?.cache ?? null);
    return new Response(plainBytes, { status: 200 });
  },
});
assert.deepEqual(fetchedNoStore, { ok: true });
assert.deepEqual(initCaches, ["no-store"]);

delete globalThis.caches;
"""
    proc = subprocess.run(
        [node, "--input-type=module", "-", str(JS_DIR)],
        input=script,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"


def test_text_params_js_and_decimal_parity() -> None:
    from decimal import ROUND_HALF_UP, Decimal

    node = shutil.which("node")
    assert node is not None
    # Exact Python Decimal parity values for powScaledBigInt
    q6 = Decimal("0.000001")
    cases = [
        (Decimal("1.010000"), 0, 6),
        (Decimal("1.010000"), 1, 6),
        (Decimal("1.012500"), 12, 6),
        (Decimal("1.005500"), 24, 6),
        (Decimal("0.987654"), 5, 6),
    ]
    expected_results = []
    for base, exp, scale in cases:
        acc = Decimal("1").quantize(q6)
        b = base
        e = exp
        while e > 0:
            if e & 1:
                acc = (acc * b).quantize(q6, rounding=ROUND_HALF_UP)
            e //= 2
            if e > 0:
                b = (b * b).quantize(q6, rounding=ROUND_HALF_UP)
        expected_results.append(str(int(acc * (10**scale))))

    script = f"""
import assert from "node:assert/strict";
import path from "node:path";
import {{ pathToFileURL }} from "node:url";

const jsDir = process.argv[2];
const mod = await import(pathToFileURL(path.join(jsDir, "text-params.js")).href);

assert.equal(mod.foldText("  São   José dos   Câmpus  "), "SAO JOSE DOS CAMPUS");
assert.equal(mod.foldText("Atenção Básica", {{ caseMode: "lower" }}), "atencao basica");
assert.equal(mod.normalizeText("  Coração / Órgão  "), "coracao / orgao");
assert.throws(() => mod.foldText("abc", {{ caseMode: "title" }}));

const versionsBundle = {{
  versions: [
    {{ meta: {{ version: "2027-01", effective_from: "2027-01-01" }} }},
    {{ meta: {{ version: "2026-01", effective_from: "2026-01-01" }} }},
    {{ meta: {{ version: "2026-10", effective_from: "2026-10-01" }} }},
  ],
}};
assert.equal(mod.selectParamsByDate(versionsBundle, "2025-12-31").meta.version, "2026-01");
assert.equal(mod.selectParamsByDate(versionsBundle, "2026-11-15").meta.version, "2026-10");
assert.equal(mod.selectParamsByDate(versionsBundle, "2027-01-01").meta.version, "2027-01");
assert.equal(mod.selectParamsByDate(versionsBundle, null).meta.version, "2027-01");
assert.throws(() => mod.selectParamsByDate(versionsBundle, "2026-02-30"));

const mapBundle = {{
  default_competencia: "2026-10",
  parametros: {{
    "2026-10": {{ meta: {{ version: "2026-10", effective_from: "2026-10-01" }} }},
    "2027-01": {{ meta: {{ version: "2027-01", effective_from: "2027-01-01" }} }},
  }},
}};
assert.equal(mod.selectParamsByDate(mapBundle).meta.version, "2026-10");
assert.equal(mod.selectParamsByDate(mapBundle, "2027-03-01").meta.version, "2027-01");
assert.throws(() => mod.selectParamsByDate({{}}));

const cases = {[[int(b * (10**s)), e, s] for b, e, s in cases]};
const expected = {expected_results!r};
for (let i = 0; i < cases.length; i += 1) {{
  const [baseInt, exp, scale] = cases[i];
  const actual = mod.powScaledBigInt(BigInt(baseInt), exp, scale);
  assert.equal(actual.toString(), expected[i], `case ${{i}}`);
}}
assert.throws(() => mod.powScaledBigInt(100n, -1, 2));
assert.throws(() => mod.powScaledBigInt(100n, 2, -1));
"""
    proc = subprocess.run(
        [node, "--input-type=module", "-", str(JS_DIR)],
        input=script,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
