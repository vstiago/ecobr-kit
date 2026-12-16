/**
 * Componentes de navegação global do Ecossistema Aberto BR:
 * Micro-Bar entre portais e Paleta de Comandos acessível (Ctrl+K / Cmd+K).
 */

export function normalizeSearchText(raw) {
  return String(raw ?? "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[º°]/g, "o")
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

export function renderEcoMicroBar(
  hostEl,
  {
    currentSiteId = "",
    registry = null,
    includeDevLink = false,
    devUrl = "https://vstiago.github.io/dev/",
    utilsEl = null,
    doc = null,
  } = {},
) {
  if (!hostEl) return null;
  const d = doc || hostEl.ownerDocument || (typeof document !== "undefined" ? document : null);
  if (!d) return null;

  const sites = Array.isArray(registry?.sites) ? registry.sites : [];
  hostEl.innerHTML = "";

  const inner = d.createElement("div");
  inner.className = "eco-microbar-inner";

  const nav = d.createElement("nav");
  nav.className = "eco-microbar-nav";
  nav.setAttribute("aria-label", "Portais do Ecossistema Aberto BR");

  for (const site of sites) {
    if (!site?.url || !site?.navLabel) continue;
    const link = d.createElement("a");
    link.className = "eco-pill";
    link.href = site.url;
    link.textContent = site.navLabel;
    if (site.id === currentSiteId) {
      link.setAttribute("aria-current", "page");
    }
    nav.appendChild(link);
  }

  if (includeDevLink && devUrl) {
    const devLink = d.createElement("a");
    devLink.className = "eco-pill";
    devLink.href = devUrl;
    devLink.textContent = "Dev & MCP";
    if (currentSiteId === "dev") {
      devLink.setAttribute("aria-current", "page");
    }
    nav.appendChild(devLink);
  }

  inner.appendChild(nav);

  if (utilsEl) {
    utilsEl.classList?.add?.("eco-microbar-utils");
    inner.appendChild(utilsEl);
  }

  hostEl.appendChild(inner);
  return inner;
}

export function createCommandPalette({
  items = [],
  onSelect = null,
  placeholder = "Buscar ferramenta ou assunto...",
  emptyMessage = "Nenhum item encontrado para essa busca.",
  triggerEl = null,
  shortcut = true,
  doc = null,
  win = null,
} = {}) {
  const w = win || (typeof window !== "undefined" ? window : null);
  const d = doc || w?.document || (typeof document !== "undefined" ? document : null);
  if (!d) {
    throw new Error("Documento indisponível para criar a Paleta de Comandos.");
  }

  let allItems = Array.isArray(items) ? [...items] : [];
  let filtered = [...allItems];
  let activeIndex = 0;
  let lastTriggerEl = null;

  const dialog = d.createElement("dialog");
  dialog.className = "eco-cmd-dialog no-print";
  dialog.setAttribute("aria-label", "Busca rápida no portal");

  const header = d.createElement("div");
  header.className = "eco-cmd-header";

  const input = d.createElement("input");
  input.type = "search";
  input.className = "eco-cmd-search";
  input.placeholder = placeholder;
  input.setAttribute("aria-label", placeholder);
  input.setAttribute("autocomplete", "off");

  const escHint = d.createElement("span");
  escHint.className = "eco-cmd-kbd";
  escHint.textContent = "ESC";

  header.appendChild(input);
  header.appendChild(escHint);

  const list = d.createElement("ul");
  list.className = "eco-cmd-list";
  list.setAttribute("role", "listbox");

  dialog.appendChild(header);
  dialog.appendChild(list);
  d.body?.appendChild?.(dialog);

  const scoreItem = (item, normalizedQuery, tokens) => {
    if (!normalizedQuery) return 1;
    const titleNorm = normalizeSearchText(item?.title || "");
    const metaNorm = normalizeSearchText(`${item?.category || ""} ${item?.site || ""}`);
    const kwNorm = normalizeSearchText(
      Array.isArray(item?.keywords) ? item.keywords.join(" ") : item?.keywords || "",
    );
    const haystack = `${titleNorm} ${kwNorm} ${metaNorm}`;
    for (const tok of tokens) {
      if (!haystack.includes(tok)) return 0;
    }
    let score = 10;
    if (titleNorm === normalizedQuery) score += 100;
    else if (titleNorm.startsWith(normalizedQuery)) score += 60;
    else if (titleNorm.includes(normalizedQuery)) score += 35;
    if (kwNorm.includes(normalizedQuery)) score += 20;
    return score;
  };

  const renderList = () => {
    list.innerHTML = "";
    if (filtered.length === 0) {
      const emptyLi = d.createElement("li");
      emptyLi.className = "eco-cmd-empty";
      emptyLi.textContent = emptyMessage;
      list.appendChild(emptyLi);
      return;
    }

    if (activeIndex < 0 || activeIndex >= filtered.length) {
      activeIndex = 0;
    }

    filtered.forEach((item, index) => {
      const li = d.createElement("li");
      li.setAttribute("role", "option");
      li.setAttribute("aria-selected", String(index === activeIndex));

      const btn = d.createElement("button");
      btn.type = "button";
      btn.className = index === activeIndex ? "eco-cmd-item is-active" : "eco-cmd-item";

      const titleSpan = d.createElement("span");
      titleSpan.className = "eco-cmd-title";
      titleSpan.textContent = item.title || item.id || "";
      btn.appendChild(titleSpan);

      const metaText = [item.category, item.site].filter(Boolean).join(" · ");
      if (metaText) {
        const metaSpan = d.createElement("span");
        metaSpan.className = "eco-cmd-meta";
        metaSpan.textContent = metaText;
        btn.appendChild(metaSpan);
      }

      btn.addEventListener("click", () => {
        chooseItem(item);
      });

      li.appendChild(btn);
      list.appendChild(li);
    });
  };

  const applyQuery = (rawQuery) => {
    const norm = normalizeSearchText(rawQuery);
    const tokens = norm ? norm.split(/\s+/).filter(Boolean) : [];
    if (tokens.length === 0) {
      filtered = [...allItems];
    } else {
      filtered = allItems
        .map((item) => ({ item, score: scoreItem(item, norm, tokens) }))
        .filter((entry) => entry.score > 0)
        .sort((a, b) => b.score - a.score)
        .map((entry) => entry.item);
    }
    activeIndex = 0;
    renderList();
  };

  const close = () => {
    if (typeof dialog.close === "function" && dialog.open) {
      dialog.close();
    } else {
      dialog.open = false;
      dialog.removeAttribute?.("open");
    }
    if (lastTriggerEl && typeof lastTriggerEl.focus === "function") {
      lastTriggerEl.focus();
    }
  };

  const chooseItem = (item) => {
    close();
    if (typeof onSelect === "function") {
      onSelect(item);
    } else if (item?.url && w?.location) {
      w.location.href = item.url;
    }
  };

  const open = () => {
    lastTriggerEl = d.activeElement || triggerEl || null;
    input.value = "";
    applyQuery("");
    if (typeof dialog.showModal === "function") {
      if (!dialog.open) dialog.showModal();
    } else {
      dialog.open = true;
      dialog.setAttribute?.("open", "");
    }
    input.focus?.();
  };

  const onInput = () => {
    applyQuery(input.value);
  };

  const onInputKeydown = (ev) => {
    if (ev.key === "ArrowDown") {
      ev.preventDefault?.();
      if (filtered.length > 0) {
        activeIndex = (activeIndex + 1) % filtered.length;
        renderList();
      }
    } else if (ev.key === "ArrowUp") {
      ev.preventDefault?.();
      if (filtered.length > 0) {
        activeIndex = (activeIndex - 1 + filtered.length) % filtered.length;
        renderList();
      }
    } else if (ev.key === "Enter") {
      if (filtered[activeIndex]) {
        ev.preventDefault?.();
        chooseItem(filtered[activeIndex]);
      }
    } else if (ev.key === "Escape") {
      ev.preventDefault?.();
      close();
    }
  };

  const onDialogClick = (ev) => {
    if (ev.target === dialog) {
      close();
    }
  };

  const onTriggerClick = () => {
    open();
  };

  const onGlobalKeydown = (ev) => {
    if (!shortcut) return;
    if ((ev.ctrlKey || ev.metaKey) && String(ev.key || "").toLowerCase() === "k") {
      const target = ev.target;
      const tag = String(target?.tagName || "").toUpperCase();
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || target?.isContentEditable) {
        return;
      }
      ev.preventDefault?.();
      if (dialog.open) {
        close();
      } else {
        open();
      }
    }
  };

  input.addEventListener("input", onInput);
  input.addEventListener("keydown", onInputKeydown);
  dialog.addEventListener("click", onDialogClick);
  triggerEl?.addEventListener("click", onTriggerClick);
  d.addEventListener?.("keydown", onGlobalKeydown);

  return {
    open,
    close,
    getFiltered: () => [...filtered],
    getActiveIndex: () => activeIndex,
    setItems(nextItems) {
      allItems = Array.isArray(nextItems) ? [...nextItems] : [];
      applyQuery(input.value);
    },
    destroy() {
      input.removeEventListener?.("input", onInput);
      input.removeEventListener?.("keydown", onInputKeydown);
      dialog.removeEventListener?.("click", onDialogClick);
      triggerEl?.removeEventListener?.("click", onTriggerClick);
      d.removeEventListener?.("keydown", onGlobalKeydown);
      dialog.remove?.();
    },
  };
}
