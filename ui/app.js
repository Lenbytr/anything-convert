/* ==========================================================================
   Anything Convert — Apple Liquid Glass (iOS 26 / macOS Tahoe Dark)
   Motor por categorías (Imagen, Video, Audio, Documento, Archivo)
   con refracción lenticular SVG y gota deslizante Liquid Glass.
   ========================================================================== */

const CATEGORY_META = [
  {
    id: "image",
    label: "Imagen",
    subtitle: "DNG · RAW · Web · Vector · Photoshop",
    icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="9" cy="9.5" r="1.5"/><path d="M21 15l-4.5-4.5L7 20"/></svg>`,
    orbIcon: `<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="9" cy="9.5" r="1.5"/><path d="M21 15l-4.5-4.5L7 20"/></svg>`,
  },
  {
    id: "video",
    label: "Video",
    subtitle: "MP4 · MKV · MOV · WEBM · AVI · GIF · Extracción de audio",
    icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="5" width="15" height="14" rx="2.5"/><path d="M17 10l5-3v10l-5-3z"/></svg>`,
    orbIcon: `<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="5" width="15" height="14" rx="2.5"/><path d="M17 10l5-3v10l-5-3z"/></svg>`,
  },
  {
    id: "audio",
    label: "Audio",
    subtitle: "MP3 · WAV · FLAC · AAC · M4A · OGG · OPUS",
    icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18V6l11-2v12"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/></svg>`,
    orbIcon: `<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18V6l11-2v12"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/></svg>`,
  },
  {
    id: "document",
    label: "Documento",
    subtitle: "PDF · EPUB · TXT · HTML · Markdown · CBZ · Páginas a imagen",
    icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/><line x1="9" y1="13" x2="15" y2="13"/><line x1="9" y1="17" x2="13" y2="17"/></svg>`,
    orbIcon: `<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/><line x1="9" y1="13" x2="15" y2="13"/><line x1="9" y1="17" x2="13" y2="17"/></svg>`,
  },
  {
    id: "archive",
    label: "Archivo",
    subtitle: "ZIP · 7Z · TAR · TAR.GZ · TAR.BZ2 · TAR.XZ",
    icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="4" rx="1"/><path d="M5 8v10a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8"/><path d="M10 12h4"/></svg>`,
    orbIcon: `<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="4" rx="1"/><path d="M5 8v10a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8"/><path d="M10 12h4"/></svg>`,
  },
];

const RESIZE_CYCLE = ["original", "3840", "1920", "1280", "800", "50pct"];
const RESIZE_LABELS = {
  original: "100%",
  "3840": "4K",
  "1920": "1080p",
  "1280": "720p",
  "800": "800px",
  "50pct": "50%",
};

let catalog = window.__CATALOG__ || {
  formats: [],
  compat: { image: [], video: [], audio: [], document: [], archive: [] },
  defaults: { image: "PNG", video: "MP4", audio: "MP3", document: "PDF", archive: "ZIP" },
  extras: { image: ["PDF"], video: ["GIF"], audio: [], document: ["PNG", "JPG"], archive: [] },
};

let activeCategory = "image";
let targetsByCategory = { ...catalog.defaults };

let modalMode = "all"; // "all" | "global-cat" | "video-audio" | "item"
let modalTargetItemId = null;
let modalActiveCatTab = "all";

let instantMode = true;
let pinTop = false;
let contextActive = false;
let isConverting = false;
let lastOutputFolder = "";
let bridgeConnected = false;
let items = [];
let pipelines = [];
let watchFolders = [];
let appVersion = "1.2.1";
let latestUpdate = null;

const settings = {
  quality: 92,
  raw_mode: "quality",
  resize_preset: "original",
  svg_mode: "trace_color",
  bg_color: "#FFFFFF",
  dest_mode: "same",
  custom_output_dir: "",
  lossless: false,
  merge_pdf: false,
  overwrite: false,
  auto_check_updates: true,
};

function getFormatMeta(code) {
  return catalog.formats.find((f) => f.code === code) || null;
}

function getCategoryMeta(catId) {
  return CATEGORY_META.find((c) => c.id === catId) || CATEGORY_META[0];
}

function getActiveTarget() {
  return targetsByCategory[activeCategory] || catalog.defaults[activeCategory] || "PNG";
}

// --------------------------------------------------------------------------
// 1. Óptica Liquid Glass (Mapa de Refracción Convexa Squircle)
// --------------------------------------------------------------------------
function generateConvexBevelMap(size = 256, bevelRatio = 0.19) {
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  const img = ctx.createImageData(size, size);
  const data = img.data;

  for (let y = 0; y < size; y++) {
    const ny = (y / (size - 1)) * 2 - 1;
    for (let x = 0; x < size; x++) {
      const nx = (x / (size - 1)) * 2 - 1;
      const dist = Math.pow(Math.pow(Math.abs(nx), 4) + Math.pow(Math.abs(ny), 4), 0.25);
      const edgeStart = 1.0 - bevelRatio;
      let dx = 0;
      let dy = 0;

      if (dist > edgeStart) {
        const t = Math.min(1, (dist - edgeStart) / bevelRatio);
        const strength = Math.sin(t * Math.PI * 0.5);
        const len = Math.hypot(nx, ny) || 1;
        dx = (nx / len) * strength;
        dy = (ny / len) * strength;
      }

      const idx = (y * size + x) * 4;
      data[idx] = Math.round(128 + dx * 127);
      data[idx + 1] = Math.round(128 + dy * 127);
      data[idx + 2] = 128;
      data[idx + 3] = 255;
    }
  }

  ctx.putImageData(img, 0, 0);
  return canvas.toDataURL("image/png");
}

function initLiquidGlassOptics() {
  try {
    document.getElementById("lensDisplacementImg")?.setAttribute("href", generateConvexBevelMap(192, 0.24));
    document.getElementById("sheetDisplacementImg")?.setAttribute("href", generateConvexBevelMap(256, 0.14));
  } catch (_e) {}
}

let mouseFrame = false;
window.addEventListener("mousemove", (e) => {
  if (mouseFrame) return;
  mouseFrame = true;
  requestAnimationFrame(() => {
    const surfaces = document.querySelectorAll(".glass-capsule, .glass-panel, .glass-sheet");
    for (const el of surfaces) {
      const r = el.getBoundingClientRect();
      el.style.setProperty("--mx", `${e.clientX - r.left}px`);
      el.style.setProperty("--my", `${e.clientY - r.top}px`);
    }
    mouseFrame = false;
  });
});

// --------------------------------------------------------------------------
// 2. Arranque y Puente con PyWebView
// --------------------------------------------------------------------------
document.addEventListener("DOMContentLoaded", () => {
  initLiquidGlassOptics();
  renderCategoryTabs();
  renderHeroAndShelf();
  bindEvents();
  syncUI();
  connectBridge();
});

window.addEventListener("pywebviewready", () => connectBridge());
window.addEventListener("resize", () => requestAnimationFrame(positionSlidingLiquidPill));

function connectBridge(attempt = 0) {
  if (bridgeConnected) return;
  if (window.pywebview && window.pywebview.api) {
    bridgeConnected = true;
    window.pywebview.api
      .get_initial_state()
      .then((state) => {
        if (state.catalog && Array.isArray(state.catalog.formats)) {
          catalog = state.catalog;
        }
        if (state.settings) {
          const s = state.settings;
          Object.assign(settings, {
            quality: s.quality ?? settings.quality,
            raw_mode: s.raw_mode ?? settings.raw_mode,
            resize_preset: s.resize_preset ?? settings.resize_preset,
            svg_mode: s.svg_mode ?? settings.svg_mode,
            bg_color: s.bg_color ?? settings.bg_color,
            dest_mode: s.dest_mode ?? settings.dest_mode,
            custom_output_dir: s.custom_output_dir ?? settings.custom_output_dir,
            lossless: !!s.lossless,
            merge_pdf: !!s.merge_pdf,
            overwrite: !!s.overwrite,
            auto_check_updates: s.auto_check_updates !== false,
          });
          if (s.active_category && catalog.compat[s.active_category]) {
            activeCategory = s.active_category;
          }
          targetsByCategory = { ...catalog.defaults, ...(s.targets_by_category || {}) };
          instantMode = s.auto_convert !== false;
          pinTop = !!s.always_on_top;
        }
        if (state.version) appVersion = state.version;
        if (Array.isArray(state.pipelines)) pipelines = state.pipelines;
        if (Array.isArray(state.watch_folders)) watchFolders = state.watch_folders;
        contextActive = !!state.context_menu_installed;

        renderCategoryTabs();
        renderHeroAndShelf();
        syncUI();

        if (state.initial_items && state.initial_items.length > 0) {
          ingestItems(state.initial_items);
        }

        if (settings.auto_check_updates) {
          setTimeout(() => runUpdateCheck(false), 1200);
        }
      })
      .catch(() => {});
    return;
  }
  if (attempt < 50) {
    setTimeout(() => connectBridge(attempt + 1), 100);
  }
}

// --------------------------------------------------------------------------
// 3. Pestañas de Categoría + Estante Dinámico de Formatos
// --------------------------------------------------------------------------
function renderCategoryTabs() {
  const wrap = document.getElementById("categoryTabs");
  wrap.innerHTML = "";

  for (const cat of CATEGORY_META) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.role = "tab";
    btn.dataset.category = cat.id;
    btn.setAttribute("aria-selected", String(cat.id === activeCategory));
    btn.className = `seg-cat-btn ${cat.id === activeCategory ? "active" : ""}`;
    btn.innerHTML = `${cat.icon}<span>${cat.label}</span>`;
    btn.addEventListener("click", () => selectCategory(cat.id));
    wrap.appendChild(btn);
  }

  positionSlidingLiquidPill();
}

function positionSlidingLiquidPill() {
  const pill = document.getElementById("slidingPill");
  const activeBtn = document.querySelector(".seg-cat-btn.active");
  if (!activeBtn || !pill) {
    if (pill) pill.style.opacity = "0";
    return;
  }
  pill.style.opacity = "1";
  pill.style.width = `${activeBtn.offsetWidth}px`;
  pill.style.transform = `translate3d(${activeBtn.offsetLeft}px, 0, 0)`;
}

function selectCategory(catId) {
  if (!catalog.compat[catId]) return;
  activeCategory = catId;
  renderCategoryTabs();
  renderHeroAndShelf();
  syncUI();
  persistSettings();
  setStatus(`${getCategoryMeta(catId).label} → ${getActiveTarget()}`);
}

function getShelfCodesForCategory(catId) {
  const featured = catalog.formats
    .filter((f) => f.category === catId && f.featured !== false)
    .map((f) => f.code);
  const extras = (catalog.extras && catalog.extras[catId]) || [];
  const combined = [...featured];
  for (const ex of extras) {
    if (!combined.includes(ex)) combined.push(ex);
  }
  const current = targetsByCategory[catId];
  if (current && !combined.includes(current)) {
    combined.push(current);
  }
  return combined;
}

function renderHeroAndShelf() {
  const meta = getCategoryMeta(activeCategory);
  const activeTarget = getActiveTarget();

  document.getElementById("heroLensOrb").innerHTML = meta.orbIcon;
  document.getElementById("heroTitle").textContent =
    activeCategory === "image"
      ? "Suelta tus imágenes aquí"
      : activeCategory === "video"
      ? "Suelta tus videos aquí"
      : activeCategory === "audio"
      ? "Suelta tus audios aquí"
      : activeCategory === "document"
      ? "Suelta tus documentos aquí"
      : "Suelta tus comprimidos aquí";
  document.getElementById("heroSub").innerHTML =
    `${meta.subtitle} — convertir a <strong id="lblHeroTarget">${escapeHtml(activeTarget)}</strong>`;

  const shelf = document.getElementById("formatShelf");
  shelf.innerHTML = "";

  const label = document.createElement("span");
  label.className = "shelf-label";
  label.textContent = "Convertir a";
  shelf.appendChild(label);

  const codes = getShelfCodesForCategory(activeCategory);
  for (const code of codes) {
    const fMeta = getFormatMeta(code);
    const pill = document.createElement("button");
    pill.type = "button";
    pill.dataset.format = code;
    pill.className = `shelf-pill ${code === activeTarget ? "active" : ""}`;
    pill.textContent = code;
    if (fMeta) pill.title = fMeta.desc;
    pill.addEventListener("click", () => selectCategoryTarget(activeCategory, code));
    shelf.appendChild(pill);
  }

  // Botón contextual "+ más" para Imagen (los 38 formatos) o "Extraer audio…" para Video
  if (activeCategory === "image") {
    const totalImg = (catalog.compat.image || []).length;
    const more = document.createElement("button");
    more.type = "button";
    more.className = "shelf-more-btn";
    more.id = "btnShelfMore";
    more.textContent = `+ más (${totalImg})`;
    more.addEventListener("click", () => openFormatSheet("global-cat", null, "image"));
    shelf.appendChild(more);
  } else if (activeCategory === "video") {
    const extBtn = document.createElement("button");
    extBtn.type = "button";
    extBtn.className = "shelf-more-btn";
    extBtn.id = "btnExtractAudio";
    extBtn.textContent = "Extraer audio…";
    extBtn.addEventListener("click", () => openFormatSheet("video-audio", null, "audio"));
    shelf.appendChild(extBtn);
  } else if (activeCategory === "document") {
    const moreDoc = document.createElement("button");
    moreDoc.type = "button";
    moreDoc.className = "shelf-more-btn";
    moreDoc.textContent = "+ imagen";
    moreDoc.addEventListener("click", () => openFormatSheet("global-cat", null, "document"));
    shelf.appendChild(moreDoc);
  }
}

function selectCategoryTarget(catId, code) {
  targetsByCategory[catId] = code;
  if (activeCategory === catId) {
    renderHeroAndShelf();
  }
  for (const it of items) {
    if (it.category === catId && (catalog.compat[catId] || []).includes(code)) {
      it.targetFormat = code;
      if (it.status === "done") it.status = "ready";
    }
  }
  renderFilesList();
  persistSettings();
  setStatus(`${getCategoryMeta(catId).label} → ${code}`);
}

// --------------------------------------------------------------------------
// 4. Eventos Globales
// --------------------------------------------------------------------------
function bindEvents() {
  document.getElementById("btnInstant").addEventListener("click", () => {
    instantMode = !instantMode;
    syncUI();
    persistSettings();
    setStatus(instantMode ? "Conversión automática al soltar activada" : "Modo cola manual activado");
  });

  document.getElementById("btnPin").addEventListener("click", async () => {
    pinTop = !pinTop;
    syncUI();
    if (window.pywebview?.api) await window.pywebview.api.set_always_on_top(pinTop);
    persistSettings();
  });

  document.getElementById("btnContext").addEventListener("click", async () => {
    if (!window.pywebview?.api) return;
    const res = await window.pywebview.api.toggle_context_menu();
    contextActive = !!res.installed;
    syncUI();
    setStatus(res.message);
  });

  document.getElementById("btnShortcut").addEventListener("click", async () => {
    if (!window.pywebview?.api) return;
    const res = await window.pywebview.api.make_desktop_shortcut();
    setStatus(res.message);
  });

  // Acerca de Anything Convert
  document.getElementById("btnAbout").addEventListener("click", openAboutSheet);
  document.getElementById("btnCloseAbout").addEventListener("click", closeAboutSheet);
  document.getElementById("aboutModal").addEventListener("click", closeAboutSheet);
  document.getElementById("btnAboutCheckUpdates").addEventListener("click", () => runUpdateCheck(true));

  // Selector directo de carpeta de salida en el dock
  document.getElementById("pillOutputDir").addEventListener("click", pickOutputFolderQuick);
  document.getElementById("btnResetOutputDir").addEventListener("click", () => {
    settings.dest_mode = "same";
    settings.custom_output_dir = "";
    syncUI();
    persistSettings();
    setStatus("Salida: misma carpeta del archivo original");
  });

  document.getElementById("btnSettings").addEventListener("click", openSettingsSheet);
  document.getElementById("pillQuality").addEventListener("click", openSettingsSheet);

  // Actualizaciones
  document.getElementById("btnCheckUpdates").addEventListener("click", () => runUpdateCheck(true));
  document.getElementById("btnInstallUpdate").addEventListener("click", triggerInstallUpdate);
  document.getElementById("btnBannerUpdate").addEventListener("click", triggerInstallUpdate);
  document.getElementById("btnBannerDismiss").addEventListener("click", () => {
    document.getElementById("updateBanner").hidden = true;
  });

  // Cancelar lote activo
  document.getElementById("btnCancel").addEventListener("click", async () => {
    if (!window.pywebview?.api || !isConverting) return;
    setStatus("Cancelando conversión…");
    await window.pywebview.api.cancel_batch();
  });

  // Cadenas de bloques y Carpetas vigiladas
  document.getElementById("btnPipelines").addEventListener("click", openPipelinesSheet);
  document.getElementById("btnClosePipelines").addEventListener("click", closePipelinesSheet);
  document.getElementById("pipelinesModal").addEventListener("click", closePipelinesSheet);
  document.getElementById("tabPipelines").addEventListener("click", () => switchPipeTab("pipelines"));
  document.getElementById("tabWatchers").addEventListener("click", () => switchPipeTab("watchers"));
  document.getElementById("btnCreatePipeline").addEventListener("click", createPipelineFromForm);
  document.getElementById("btnPickWatchFolder").addEventListener("click", async () => {
    if (!window.pywebview?.api) return;
    const f = await window.pywebview.api.pick_output_folder();
    if (f) document.getElementById("watchFolderInput").value = f;
  });
  document.getElementById("btnAddWatch").addEventListener("click", addWatchRuleFromForm);

  document.getElementById("pillRawMode").addEventListener("click", () => {
    settings.raw_mode = settings.raw_mode === "quality" ? "turbo" : "quality";
    syncUI();
    persistSettings();
    setStatus(settings.raw_mode === "quality" ? "DNG: Sensor completo LibRaw" : "DNG: Modo Turbo ultrarrápido");
  });

  document.getElementById("pillResize").addEventListener("click", () => {
    const idx = RESIZE_CYCLE.indexOf(settings.resize_preset);
    settings.resize_preset = RESIZE_CYCLE[(idx + 1) % RESIZE_CYCLE.length];
    syncUI();
    persistSettings();
    setStatus(`Resolución de salida: ${RESIZE_LABELS[settings.resize_preset]}`);
  });

  document.getElementById("btnAllFormats").addEventListener("click", () => openFormatSheet("all", null, "all"));
  document.getElementById("btnCloseFmtModal").addEventListener("click", closeFormatSheet);
  document.getElementById("formatModal").addEventListener("click", closeFormatSheet);
  document.getElementById("formatSearchInput").addEventListener("input", renderFormatsGrid);

  const closeSavePrefs = () => {
    readPrefsFromDOM();
    document.getElementById("settingsModal").classList.remove("open");
    syncUI();
    persistSettings();
  };
  document.getElementById("btnSaveSettings").addEventListener("click", closeSavePrefs);
  document.getElementById("settingsModal").addEventListener("click", closeSavePrefs);

  document.getElementById("rngQuality").addEventListener("input", (e) => {
    const q = parseInt(e.target.value, 10) || 92;
    settings.quality = q;
    document.getElementById("lblModalQuality").textContent = `${q}%`;
    document.getElementById("txtQuality").textContent = `${q}%`;
  });

  document.getElementById("btnChooseOutFolder").addEventListener("click", async () => {
    if (!window.pywebview?.api) return;
    const chosen = await window.pywebview.api.pick_output_folder();
    if (chosen) {
      settings.custom_output_dir = chosen;
      settings.dest_mode = "custom";
      document.getElementById("selDestMode").value = "custom";
      syncUI();
    }
  });

  document.getElementById("btnPickFiles").addEventListener("click", pickFilesNative);
  document.getElementById("btnPickFolder").addEventListener("click", pickFolderNative);
  document.getElementById("btnPaste").addEventListener("click", pasteClipboardNative);

  document.getElementById("btnClear").addEventListener("click", () => {
    if (isConverting) return;
    items = [];
    renderFilesList();
    document.getElementById("progressFill").style.width = "0%";
    setStatus("Lista limpia");
  });

  document.getElementById("btnOpenDest").addEventListener("click", () => {
    if (lastOutputFolder && window.pywebview?.api) {
      window.pywebview.api.open_folder(lastOutputFolder);
    }
  });

  document.getElementById("btnConvertNow").addEventListener("click", () => startBatchConversion(true));

  // Drag & Drop visual
  const stage = document.getElementById("dropStage");
  let depth = 0;

  window.addEventListener("dragenter", (e) => {
    e.preventDefault();
    depth++;
    stage.classList.add("drag-over");
  });

  window.addEventListener("dragover", (e) => e.preventDefault());

  window.addEventListener("dragleave", (e) => {
    e.preventDefault();
    depth = Math.max(0, depth - 1);
    if (depth === 0) stage.classList.remove("drag-over");
  });

  window.addEventListener("drop", async (e) => {
    e.preventDefault();
    depth = 0;
    stage.classList.remove("drag-over");

    if (e.dataTransfer?.files?.length > 0) {
      const list = Array.from(e.dataTransfer.files);
      const hasNative = list.some((f) => f.pywebviewFullPath || f.path);
      if (!hasNative && window.pywebview?.api) {
        for (const f of list) {
          const buf = await f.arrayBuffer();
          const b64 = bufferToBase64(buf);
          const reg = await window.pywebview.api.ingest_dropped_blob(f.name, b64);
          if (reg && reg.length) ingestItems(reg);
        }
      }
    }
  });

  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeFormatSheet();
      closePipelinesSheet();
      closeAboutSheet();
      document.getElementById("settingsModal").classList.remove("open");
    }
    const tag = document.activeElement?.tagName;
    if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;

    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "v") {
      e.preventDefault();
      pasteClipboardNative();
    } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "o") {
      e.preventDefault();
      pickFilesNative();
    } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      openFormatSheet("all", null, "all");
    }
  });
}

function bufferToBase64(buffer) {
  let bin = "";
  const bytes = new Uint8Array(buffer);
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
  }
  return btoa(bin);
}

// --------------------------------------------------------------------------
// 5. Spotlight Sheet de Formatos (filtrable por categoría o compatibilidad)
// --------------------------------------------------------------------------
function openFormatSheet(mode, itemId = null, defaultTab = "all") {
  modalMode = mode;
  modalTargetItemId = itemId;
  modalActiveCatTab = defaultTab;
  document.getElementById("formatSearchInput").value = "";
  renderModalCatTabs();
  renderFormatsGrid();
  document.getElementById("formatModal").classList.add("open");
  setTimeout(() => document.getElementById("formatSearchInput").focus(), 40);
}

function closeFormatSheet() {
  document.getElementById("formatModal").classList.remove("open");
}

function renderModalCatTabs() {
  const box = document.getElementById("modalCatTabs");
  box.innerHTML = "";

  if (modalMode === "video-audio") {
    const label = document.createElement("span");
    label.className = "shelf-label";
    label.textContent = "Extraer pista de audio en formato:";
    box.appendChild(label);
    return;
  }

  if (modalMode === "item") {
    const it = items.find((x) => x.id === modalTargetItemId);
    const catName = it ? getCategoryMeta(it.category).label : "";
    const label = document.createElement("span");
    label.className = "shelf-label";
    label.textContent = `Formatos compatibles con ${catName}:`;
    box.appendChild(label);
    return;
  }

  const tabs =
    modalMode === "global-cat" && activeCategory === "image"
      ? [{ id: "all", label: "Todos" }, ...getImageGroupTabs()]
      : [{ id: "all", label: "Todos" }, ...CATEGORY_META.map((c) => ({ id: c.id, label: c.label }))];

  for (const tab of tabs) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = `sheet-cat-btn ${tab.id === modalActiveCatTab ? "active" : ""}`;
    b.textContent = tab.label;
    b.addEventListener("click", () => {
      modalActiveCatTab = tab.id;
      renderModalCatTabs();
      renderFormatsGrid();
    });
    box.appendChild(b);
  }
}

function getImageGroupTabs() {
  const groups = [];
  const allowed = new Set(catalog.compat.image || []);
  for (const f of catalog.formats) {
    if (allowed.has(f.code) && f.group && !groups.includes(f.group)) {
      groups.push(f.group);
    }
  }
  return groups.map((g) => ({ id: `grp:${g}`, label: g }));
}

function getFormatsForModal() {
  const q = document.getElementById("formatSearchInput").value.trim().toLowerCase();
  let pool = [];

  if (modalMode === "video-audio") {
    const videoCompat = new Set(catalog.compat.video || []);
    pool = catalog.formats.filter((f) => f.category === "audio" && videoCompat.has(f.code));
  } else if (modalMode === "item") {
    const it = items.find((x) => x.id === modalTargetItemId);
    const compat = new Set(it ? catalog.compat[it.category] || [] : []);
    pool = catalog.formats.filter((f) => compat.has(f.code));
  } else if (modalMode === "global-cat") {
    const compat = new Set(catalog.compat[activeCategory] || []);
    pool = catalog.formats.filter((f) => compat.has(f.code));
    if (modalActiveCatTab.startsWith("grp:")) {
      const grp = modalActiveCatTab.slice(4);
      pool = pool.filter((f) => f.group === grp);
    }
  } else {
    pool =
      modalActiveCatTab === "all"
        ? catalog.formats
        : catalog.formats.filter((f) => f.category === modalActiveCatTab);
  }

  if (q) {
    pool = pool.filter(
      (f) =>
        f.code.toLowerCase().includes(q) ||
        f.desc.toLowerCase().includes(q) ||
        (f.ext || "").toLowerCase().includes(q) ||
        (f.group || "").toLowerCase().includes(q)
    );
  }
  return pool;
}

function renderFormatsGrid() {
  const grid = document.getElementById("formatsMatrix");
  grid.innerHTML = "";

  const currentCode =
    modalMode === "item"
      ? items.find((x) => x.id === modalTargetItemId)?.targetFormat || getActiveTarget()
      : getActiveTarget();

  const filtered = getFormatsForModal();
  if (filtered.length === 0) {
    grid.innerHTML = `<div class="sheet-empty">Sin formatos que coincidan con la búsqueda</div>`;
    return;
  }

  for (const f of filtered) {
    const tile = document.createElement("button");
    tile.type = "button";
    tile.className = `sheet-fmt-tile ${f.code === currentCode ? "selected" : ""}`;
    tile.innerHTML = `
      <span class="tile-code">${escapeHtml(f.code)}</span>
      <span class="tile-desc">${escapeHtml(f.desc)}</span>
    `;
    tile.addEventListener("click", () => {
      if (modalMode === "video-audio") {
        selectCategoryTarget("video", f.code);
      } else if (modalMode === "item") {
        const it = items.find((x) => x.id === modalTargetItemId);
        if (it) {
          it.targetFormat = f.code;
          if (it.status === "done") it.status = "ready";
          renderFilesList();
          if (instantMode) startBatchConversion(false, [it.id]);
        }
      } else if (modalMode === "global-cat") {
        selectCategoryTarget(activeCategory, f.code);
      } else {
        activeCategory = f.category;
        selectCategoryTarget(f.category, f.code);
        renderCategoryTabs();
        renderHeroAndShelf();
        syncUI();
      }
      closeFormatSheet();
    });
    grid.appendChild(tile);
  }
}

// --------------------------------------------------------------------------
// 6. Flujo de Archivos y Conversión Local
// --------------------------------------------------------------------------
async function pickFilesNative() {
  if (!window.pywebview?.api || isConverting) return;
  const reg = await window.pywebview.api.pick_files();
  if (reg && reg.length > 0) ingestItems(reg);
}

async function pickFolderNative() {
  if (!window.pywebview?.api || isConverting) return;
  const reg = await window.pywebview.api.pick_folder();
  if (reg && reg.length > 0) ingestItems(reg);
}

async function pasteClipboardNative() {
  if (!window.pywebview?.api || isConverting) return;
  const res = await window.pywebview.api.paste_clipboard();
  if (res.items && res.items.length > 0) {
    ingestItems(res.items);
  } else if (res.message) {
    setStatus(res.message);
  }
}

window.onNativeFilesDropped = function (registeredItems) {
  if (registeredItems && registeredItems.length > 0) {
    ingestItems(registeredItems);
  } else {
    setStatus("Ningún archivo compatible detectado");
  }
};

function ingestItems(newItems) {
  const uniqueCats = new Set(newItems.map((r) => r.category).filter((c) => c && catalog.compat[c]));
  if (uniqueCats.size === 1) {
    const onlyCat = [...uniqueCats][0];
    if (onlyCat !== activeCategory) {
      activeCategory = onlyCat;
      renderCategoryTabs();
      renderHeroAndShelf();
      syncUI();
      persistSettings();
    }
  }

  const addedIds = [];
  for (const raw of newItems) {
    const cat = raw.category && catalog.compat[raw.category] ? raw.category : "image";
    const targetFmt = targetsByCategory[cat] || catalog.defaults[cat] || "PNG";
    const existing = items.find((x) => x.path === raw.path);
    if (existing) {
      existing.category = cat;
      existing.targetFormat = targetFmt;
      existing.status = "ready";
      existing.livePct = 0;
      existing.timeText = "";
      existing.diffText = "";
      addedIds.push(existing.id);
    } else {
      const entry = {
        id: raw.id,
        path: raw.path,
        name: raw.name,
        ext: raw.ext,
        category: cat,
        kind: raw.kind || cat,
        sizeText: raw.size_text,
        targetFormat: targetFmt,
        status: "ready",
        livePct: 0,
        thumb: raw.thumb || "",
        outputSizeText: "",
        diffText: "",
        diffPct: 0,
        timeText: "",
        outputPath: "",
        error: "",
      };
      items.unshift(entry);
      addedIds.push(entry.id);
      loadThumb(entry);
    }
  }

  renderFilesList();

  if (instantMode) {
    startBatchConversion(false, addedIds);
  } else {
    setStatus(`${newItems.length} archivo(s) en cola`);
  }
}

async function loadThumb(entry) {
  if (entry.thumb || !window.pywebview?.api) return;
  try {
    const dataUrl = await window.pywebview.api.get_thumbnail(entry.path);
    if (dataUrl) {
      entry.thumb = dataUrl;
      const el = document.getElementById(`thumb-${entry.id}`);
      if (el) el.innerHTML = `<img src="${dataUrl}" alt="" />`;
    }
  } catch (_e) {}
}

async function startBatchConversion(convertAll = true, specificIds = null) {
  if (isConverting || items.length === 0 || !window.pywebview?.api) return;

  let targets = [];
  if (specificIds) {
    const s = new Set(specificIds);
    targets = items.filter((x) => s.has(x.id));
  } else if (convertAll) {
    const pending = items.filter((x) => x.status !== "done");
    targets = pending.length > 0 ? pending : items;
  }
  if (targets.length === 0) return;

  isConverting = true;
  document.getElementById("progressFill").style.width = "8%";
  document.getElementById("lblConvertNow").textContent = "Convirtiendo…";
  document.getElementById("btnCancel").hidden = false;

  for (const t of targets) {
    t.status = "working";
    t.livePct = 0;
    t.error = "";
  }
  renderFilesList();

  const jobs = targets.map((t) => ({
    id: t.id,
    path: t.path,
    target_format: t.targetFormat,
  }));

  setStatus(`Convirtiendo ${targets.length} archivo(s)…`);
  await window.pywebview.api.start_batch(jobs, settings);
}

window.onConversionItemLive = function (ev) {
  const it = items.find((x) => x.id === ev.id);
  if (!it || it.status !== "working") return;
  const pct = Math.max(0, Math.min(99, parseInt(ev.pct, 10) || 0));
  it.livePct = pct;
  const stateEl = document.getElementById(`state-${it.id}`);
  if (stateEl) {
    stateEl.textContent = `${pct}%`;
  }
};

window.onConversionItemProgress = function (ev) {
  const pct = Math.round((ev.done / Math.max(1, ev.total)) * 100);
  document.getElementById("progressFill").style.width = `${pct}%`;

  const it = items.find((x) => x.id === ev.id);
  if (!it) return;

  if (ev.success) {
    it.status = "done";
    it.livePct = 100;
    it.outputPath = ev.output_path;
    it.outputSizeText = ev.output_size_text;
    it.diffText = ev.diff_text;
    it.diffPct = ev.diff_pct;
    it.timeText = `${Math.round(ev.elapsed_ms)} ms`;
    if (ev.output_folder) {
      lastOutputFolder = ev.output_folder;
      document.getElementById("btnOpenDest").hidden = false;
    }
  } else {
    it.status = "error";
    it.error = ev.error || "Error";
  }

  updateRowDOM(it);
};

window.onConversionBatchDone = function (summary) {
  isConverting = false;
  document.getElementById("progressFill").style.width = "100%";
  document.getElementById("lblConvertNow").textContent = "Convertir";
  document.getElementById("btnCancel").hidden = true;
  setStatus(summary.message);
  setTimeout(() => {
    if (!isConverting) document.getElementById("progressFill").style.width = "0%";
  }, 1600);
};

// --------------------------------------------------------------------------
// 6b. Auto-updater, Cadenas de Bloques y Carpetas Vigiladas
// --------------------------------------------------------------------------
async function runUpdateCheck(manual = false) {
  if (!window.pywebview?.api) return;
  const lbl = document.getElementById("lblUpdateStatus");
  const aboutLbl = document.getElementById("aboutUpdateStatus");
  const btnInstall = document.getElementById("btnInstallUpdate");
  const btnCheck = document.getElementById("btnCheckUpdates");
  const btnAboutCheck = document.getElementById("btnAboutCheckUpdates");
  const setUpdateMsg = (msg, showAbout = false) => {
    lbl.textContent = msg;
    if (aboutLbl && (showAbout || !aboutLbl.hidden)) {
      aboutLbl.textContent = msg;
      aboutLbl.hidden = false;
    }
  };
  if (manual) {
    setUpdateMsg("Comprobando en GitHub…", true);
    btnCheck.disabled = true;
    if (btnAboutCheck) btnAboutCheck.disabled = true;
  }
  try {
    const res = await window.pywebview.api.check_updates();
    if (res.error) {
      if (manual) setUpdateMsg(res.error, true);
      return;
    }
    if (res.available) {
      latestUpdate = res;
      setUpdateMsg(`Actualización disponible: v${res.latest}`, manual);
      btnInstall.hidden = false;
      btnInstall.textContent = `Instalar v${res.latest}`;
      document.getElementById("updateBannerText").textContent = `Actualización v${res.latest} disponible`;
      document.getElementById("updateBanner").hidden = false;
    } else {
      latestUpdate = null;
      btnInstall.hidden = true;
      if (manual) setUpdateMsg(`Estás al día (v${res.current})`, true);
    }
  } finally {
    btnCheck.disabled = false;
    if (btnAboutCheck) btnAboutCheck.disabled = false;
  }
}

async function triggerInstallUpdate() {
  if (!window.pywebview?.api || !latestUpdate) return;
  const lbl = document.getElementById("lblUpdateStatus");
  lbl.textContent = "Descargando actualización…";
  document.getElementById("updateBannerText").textContent = "Descargando actualización…";
  await window.pywebview.api.install_update(latestUpdate.setup_url || "", latestUpdate.release_url || "");
}

window.onUpdateDownloadProgress = function (ev) {
  const txt = `Descargando actualización… ${ev.pct}%`;
  document.getElementById("lblUpdateStatus").textContent = txt;
  document.getElementById("updateBannerText").textContent = txt;
};

window.onUpdateInstallResult = function (ev) {
  document.getElementById("lblUpdateStatus").textContent = ev.message || "";
  document.getElementById("updateBannerText").textContent = ev.message || "";
  setStatus(ev.message || "");
};

function openPipelinesSheet() {
  renderPipelinesList();
  renderWatchList();
  populateWatchTargetSelect();
  document.getElementById("pipelinesModal").classList.add("open");
}

function closePipelinesSheet() {
  document.getElementById("pipelinesModal").classList.remove("open");
}

function switchPipeTab(which) {
  const isPipe = which === "pipelines";
  document.getElementById("tabPipelines").classList.toggle("active", isPipe);
  document.getElementById("tabWatchers").classList.toggle("active", !isPipe);
  document.getElementById("viewPipelines").hidden = !isPipe;
  document.getElementById("viewWatchers").hidden = isPipe;
}

function describeStep(s) {
  if (s.type === "resize") return `Escala ${s.preset}`;
  if (s.type === "convert") return `→ ${s.format}`;
  if (s.type === "rename") return `Renombrar`;
  if (s.type === "extract_audio") return `+ Audio ${s.format}`;
  if (s.type === "merge_pdf") return `Unir PDF`;
  if (s.type === "pack") return `Empaquetar ${s.format}`;
  return s.type;
}

function renderPipelinesList() {
  const box = document.getElementById("pipelinesList");
  box.innerHTML = "";
  for (const p of pipelines) {
    const card = document.createElement("div");
    card.className = "pipe-card";
    const chips = (p.steps || []).map((s) => `<span class="pipe-step-chip">${escapeHtml(describeStep(s))}</span>`).join("");
    const delBtn = p.builtin
      ? ""
      : `<button type="button" class="ghost-icon-btn del act-pdel" title="Eliminar cadena">✕</button>`;
    card.innerHTML = `
      <div class="pipe-card-info">
        <div class="pipe-card-title">${escapeHtml(p.name)}</div>
        <div class="pipe-card-sub">${escapeHtml(p.description || "")}</div>
        <div class="pipe-card-chips">${chips}</div>
      </div>
      <div style="display:flex; gap:6px; align-items:center;">
        <button type="button" class="liquid-primary-pill small act-prun">Ejecutar</button>
        ${delBtn}
      </div>
    `;
    card.querySelector(".act-prun")?.addEventListener("click", () => runPipelineOnCurrentQueue(p));
    card.querySelector(".act-pdel")?.addEventListener("click", async () => {
      if (!window.pywebview?.api) return;
      pipelines = await window.pywebview.api.delete_pipeline(p.id);
      renderPipelinesList();
      populateWatchTargetSelect();
    });
    box.appendChild(card);
  }
}

async function createPipelineFromForm() {
  if (!window.pywebview?.api) return;
  const name = document.getElementById("pipeName").value.trim() || "Mi cadena";
  const fmt = document.getElementById("pipeFormat").value;
  const resize = document.getElementById("pipeResize").value;
  const rename = document.getElementById("pipeRename").value.trim();
  const pack = document.getElementById("pipePack").value;
  const audio = document.getElementById("pipeAudio").value;

  const steps = [];
  if (resize !== "original") steps.push({ type: "resize", preset: resize });
  steps.push({ type: "convert", format: fmt, quality: settings.quality, raw_mode: settings.raw_mode });
  if (rename) steps.push({ type: "rename", pattern: rename });
  if (audio) steps.push({ type: "extract_audio", format: audio, quality: 90 });
  if (pack === "PDF_MERGE") steps.push({ type: "merge_pdf", filename: name.replace(/\s+/g, "_") });
  else if (pack) steps.push({ type: "pack", format: pack, filename: name.replace(/\s+/g, "_") });

  pipelines = await window.pywebview.api.save_pipeline({
    name,
    description: steps.map(describeStep).join(" · "),
    category: "any",
    steps,
  });
  document.getElementById("pipeName").value = "";
  document.getElementById("pipeRename").value = "";
  renderPipelinesList();
  populateWatchTargetSelect();
  setStatus(`Cadena "${name}" guardada`);
}

async function runPipelineOnCurrentQueue(pipe) {
  if (!window.pywebview?.api || isConverting) return;
  if (items.length === 0) {
    setStatus("Arrastra o selecciona archivos primero para ejecutar la cadena.");
    closePipelinesSheet();
    return;
  }
  closePipelinesSheet();
  isConverting = true;
  document.getElementById("btnCancel").hidden = false;
  document.getElementById("lblConvertNow").textContent = "Ejecutando…";
  document.getElementById("progressFill").style.width = "10%";
  setStatus(`Ejecutando cadena "${pipe.name}"…`);
  await window.pywebview.api.run_pipeline_batch(
    items.map((x) => x.path),
    pipe.id,
    settings
  );
}

window.onPipelineProgress = function (ev) {
  const pct = Math.round((ev.done / Math.max(1, ev.total)) * 100);
  document.getElementById("progressFill").style.width = `${pct}%`;
  setStatus(ev.message || "Procesando cadena…");
};

window.onPipelineDone = function (ev) {
  isConverting = false;
  document.getElementById("btnCancel").hidden = true;
  document.getElementById("lblConvertNow").textContent = "Convertir";
  document.getElementById("progressFill").style.width = ev.success ? "100%" : "0%";
  if (ev.output_folder) {
    lastOutputFolder = ev.output_folder;
    document.getElementById("btnOpenDest").hidden = false;
  }
  setStatus(ev.message || "");
  setTimeout(() => {
    if (!isConverting) document.getElementById("progressFill").style.width = "0%";
  }, 1800);
};

function populateWatchTargetSelect() {
  const sel = document.getElementById("watchTarget");
  sel.innerHTML = "";
  const fmtTargets = [
    ["format:WEBP", "Formato → WEBP"],
    ["format:PNG", "Formato → PNG"],
    ["format:JPG", "Formato → JPG"],
    ["format:MP4", "Formato → MP4"],
    ["format:MP3", "Formato → MP3"],
    ["format:PDF", "Formato → PDF"],
  ];
  for (const [val, label] of fmtTargets) {
    const o = document.createElement("option");
    o.value = val;
    o.textContent = label;
    sel.appendChild(o);
  }
  for (const p of pipelines) {
    const o = document.createElement("option");
    o.value = `pipeline:${p.id}`;
    o.textContent = `Cadena → ${p.name}`;
    sel.appendChild(o);
  }
}

function renderWatchList() {
  const box = document.getElementById("watchList");
  box.innerHTML = "";
  if (watchFolders.length === 0) {
    box.innerHTML = `<div class="watch-empty">Sin carpetas vigiladas aún.</div>`;
    return;
  }
  for (const r of watchFolders) {
    const card = document.createElement("div");
    card.className = "pipe-card";
    const targetLabel =
      r.mode === "pipeline"
        ? `Cadena: ${(pipelines.find((p) => p.id === r.target) || {}).name || r.target}`
        : `→ ${r.target}`;
    card.innerHTML = `
      <div class="pipe-card-info">
        <div class="pipe-card-title">${escapeHtml(r.folder)}</div>
        <div class="pipe-card-sub">${escapeHtml(targetLabel)} · ${r.enabled ? "Activa" : "Pausada"}</div>
      </div>
      <div style="display:flex; gap:6px; align-items:center;">
        <button type="button" class="dock-action-pill act-wtog">${r.enabled ? "Pausar" : "Activar"}</button>
        <button type="button" class="ghost-icon-btn del act-wdel" title="Quitar">✕</button>
      </div>
    `;
    card.querySelector(".act-wtog")?.addEventListener("click", async () => {
      r.enabled = !r.enabled;
      watchFolders = await window.pywebview.api.save_watch_folders(watchFolders);
      renderWatchList();
    });
    card.querySelector(".act-wdel")?.addEventListener("click", async () => {
      watchFolders = watchFolders.filter((x) => x.id !== r.id);
      watchFolders = await window.pywebview.api.save_watch_folders(watchFolders);
      renderWatchList();
    });
    box.appendChild(card);
  }
}

async function addWatchRuleFromForm() {
  if (!window.pywebview?.api) return;
  const folder = document.getElementById("watchFolderInput").value.trim();
  if (!folder) {
    setStatus("Elige una carpeta para vigilar.");
    return;
  }
  const rawVal = document.getElementById("watchTarget").value;
  const [mode, target] = rawVal.split(":");
  const next = [
    ...watchFolders,
    {
      id: `w_${Date.now()}`,
      folder,
      output_dir: "",
      mode,
      target,
      quality: settings.quality,
      raw_mode: settings.raw_mode,
      enabled: true,
    },
  ];
  watchFolders = await window.pywebview.api.save_watch_folders(next);
  document.getElementById("watchFolderInput").value = "";
  renderWatchList();
  setStatus(`Carpeta vigilada agregada: ${folder}`);
}

window.onWatchFolderEvent = function (ev) {
  if (ev.output_folder) {
    lastOutputFolder = ev.output_folder;
    document.getElementById("btnOpenDest").hidden = false;
  }
  setStatus(ev.message || "Archivo procesado en carpeta vigilada");
};

// --------------------------------------------------------------------------
// 7. Renderizado Minimalista de Filas
// --------------------------------------------------------------------------
function renderFilesList() {
  const stack = document.getElementById("filesContainer");
  const hero = document.getElementById("dropStage");
  const col = document.getElementById("contentColumn");
  const btnClear = document.getElementById("btnClear");

  if (items.length === 0) {
    stack.hidden = true;
    stack.innerHTML = "";
    hero.classList.remove("compact");
    col.classList.remove("has-items");
    btnClear.hidden = true;
    return;
  }

  stack.hidden = false;
  hero.classList.add("compact");
  col.classList.add("has-items");
  btnClear.hidden = false;
  stack.innerHTML = "";

  for (const item of items) {
    const row = document.createElement("div");
    row.className = "file-item";
    row.id = `row-${item.id}`;
    row.innerHTML = buildItemHTML(item);
    stack.appendChild(row);
    bindItemActions(row, item);
  }
}

function buildItemHTML(item) {
  const badgeCls =
    item.kind === "raw"
      ? "is-raw"
      : item.category === "video"
      ? "is-video"
      : item.category === "audio"
      ? "is-audio"
      : item.category === "document"
      ? "is-document"
      : item.category === "archive"
      ? "is-archive"
      : "";

  const thumbHTML = item.thumb
    ? `<img src="${item.thumb}" alt="" />`
    : `<span>${escapeHtml(item.ext)}</span>`;

  let metaHTML = `${escapeHtml(item.ext)} · ${escapeHtml(item.sizeText)}`;
  if (item.status === "done" && item.outputSizeText) {
    const badge =
      item.diffPct <= 0
        ? `<span class="saved-badge">${escapeHtml(item.diffText)}</span>`
        : escapeHtml(item.diffText);
    metaHTML = `${escapeHtml(item.sizeText)} → ${escapeHtml(item.outputSizeText)} · ${badge}`;
  } else if (item.status === "error") {
    metaHTML = `<span style="color:var(--accent-red);">${escapeHtml(item.error.slice(0, 46))}</span>`;
  }

  let stateHTML = `<span class="item-state state-txt-ready" id="state-${item.id}">En cola</span>`;
  if (item.status === "working") {
    const label = item.livePct > 0 ? `${item.livePct}%` : "Procesando…";
    stateHTML = `<span class="item-state state-txt-working" id="state-${item.id}">${label}</span>`;
  } else if (item.status === "done") {
    stateHTML = `<span class="item-state state-txt-done" id="state-${item.id}">${escapeHtml(item.timeText)}</span>`;
  } else if (item.status === "error") {
    stateHTML = `<span class="item-state state-txt-error" id="state-${item.id}">Error</span>`;
  }

  const openBtns =
    item.status === "done" && item.outputPath
      ? `
        <button type="button" class="ghost-icon-btn act-open" title="Abrir archivo">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
            <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" /><polyline points="15 3 21 3 21 9" /><line x1="10" y1="14" x2="21" y2="3" />
          </svg>
        </button>
        <button type="button" class="ghost-icon-btn act-reveal" title="Mostrar en carpeta">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
            <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />
          </svg>
        </button>
      `
      : `
        <button type="button" class="ghost-icon-btn act-run" title="Convertir ahora">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
            <polygon points="5 3 19 12 5 21 5 3" />
          </svg>
        </button>
      `;

  return `
    <div class="item-thumb ${badgeCls}" id="thumb-${item.id}">${thumbHTML}</div>
    <div class="item-info">
      <div class="item-name" title="${escapeHtml(item.name)}">${escapeHtml(item.name)}</div>
      <div class="item-meta">${metaHTML}</div>
    </div>
    <button type="button" class="item-format-pill act-fmt" title="Cambiar formato de salida">
      <span style="opacity:0.55; font-weight:400;">→</span>
      <span>${escapeHtml(item.targetFormat)}</span>
    </button>
    ${stateHTML}
    <div class="item-actions">
      ${openBtns}
      <button type="button" class="ghost-icon-btn del act-del" title="Quitar">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round">
          <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
        </svg>
      </button>
    </div>
  `;
}

function bindItemActions(row, item) {
  row.querySelector(".act-fmt")?.addEventListener("click", () => openFormatSheet("item", item.id));
  row.querySelector(".act-run")?.addEventListener("click", () => startBatchConversion(false, [item.id]));
  row.querySelector(".act-open")?.addEventListener("click", () => {
    if (item.outputPath && window.pywebview?.api) window.pywebview.api.open_file(item.outputPath);
  });
  row.querySelector(".act-reveal")?.addEventListener("click", () => {
    if (item.outputPath && window.pywebview?.api) window.pywebview.api.reveal_file(item.outputPath);
  });
  row.querySelector(".act-del")?.addEventListener("click", () => {
    if (isConverting) return;
    items = items.filter((x) => x.id !== item.id);
    renderFilesList();
  });
}

function updateRowDOM(item) {
  const row = document.getElementById(`row-${item.id}`);
  if (!row) return;
  row.innerHTML = buildItemHTML(item);
  bindItemActions(row, item);
}

// --------------------------------------------------------------------------
// 8. Sincronización de Preferencias y Controles Contextuales
// --------------------------------------------------------------------------
function openAboutSheet() {
  document.getElementById("aboutVersion").textContent = `v${appVersion}`;
  document.getElementById("aboutModal").classList.add("open");
}

function closeAboutSheet() {
  document.getElementById("aboutModal").classList.remove("open");
}

function getFolderBasename(folderPath) {
  const cleaned = String(folderPath || "").replace(/[\\/]+$/, "");
  if (!cleaned) return folderPath || "";
  const parts = cleaned.split(/[\\/]/);
  return parts[parts.length - 1] || cleaned;
}

async function pickOutputFolderQuick() {
  if (!window.pywebview?.api) return;
  const chosen = await window.pywebview.api.pick_output_folder();
  if (chosen) {
    settings.custom_output_dir = chosen;
    settings.dest_mode = "custom";
    syncUI();
    persistSettings();
    setStatus(`Salida: ${chosen}`);
  }
}

function openSettingsSheet() {
  syncUI();
  document.getElementById("settingsModal").classList.add("open");
}

function syncUI() {
  document.getElementById("btnInstant").classList.toggle("active", instantMode);
  document.getElementById("btnPin").classList.toggle("active", pinTop);
  document.getElementById("btnContext").classList.toggle("active", contextActive);

  // Visibilidad contextual de controles en el dock inferior
  document.getElementById("pillQuality").hidden = !["image", "video", "audio"].includes(activeCategory);
  document.getElementById("pillRawMode").hidden = activeCategory !== "image";
  document.getElementById("pillResize").hidden = !["image", "video"].includes(activeCategory);

  document.getElementById("txtQuality").textContent = `${settings.quality}%`;
  document.getElementById("txtRawMode").textContent = settings.raw_mode === "turbo" ? "DNG Turbo" : "DNG Sensor";
  document.getElementById("txtResize").textContent = RESIZE_LABELS[settings.resize_preset] || "100%";

  document.getElementById("rngQuality").value = settings.quality;
  document.getElementById("lblModalQuality").textContent = `${settings.quality}%`;
  document.getElementById("selRawMode").value = settings.raw_mode;
  document.getElementById("selResize").value = settings.resize_preset;
  document.getElementById("selSvgMode").value = settings.svg_mode || "trace_color";
  document.getElementById("selBgColor").value = settings.bg_color || "#FFFFFF";
  document.getElementById("selDestMode").value = settings.dest_mode || "same";
  document.getElementById("chkLossless").checked = !!settings.lossless;
  document.getElementById("chkMergePdf").checked = !!settings.merge_pdf;
  document.getElementById("chkOverwrite").checked = !!settings.overwrite;
  document.getElementById("chkAutoUpdate").checked = settings.auto_check_updates !== false;
  document.getElementById("lblAppVersion").textContent = `v${appVersion}`;
  const aboutVer = document.getElementById("aboutVersion");
  if (aboutVer) aboutVer.textContent = `v${appVersion}`;

  const lblOut = document.getElementById("lblOutFolder");
  const pillOut = document.getElementById("pillOutputDir");
  const txtOut = document.getElementById("txtOutputDir");
  const btnResetOut = document.getElementById("btnResetOutputDir");
  if (settings.dest_mode === "custom" && settings.custom_output_dir) {
    lblOut.textContent = settings.custom_output_dir;
    txtOut.textContent = `Salida: ${getFolderBasename(settings.custom_output_dir)}`;
    pillOut.title = `Guardar en: ${settings.custom_output_dir}`;
    pillOut.classList.add("is-custom");
    btnResetOut.hidden = false;
  } else {
    lblOut.textContent = "Junto al archivo original";
    txtOut.textContent = "Salida: Misma carpeta";
    pillOut.title = "Guardar junto al archivo original (clic para elegir otra carpeta)";
    pillOut.classList.remove("is-custom");
    btnResetOut.hidden = true;
  }
}

function readPrefsFromDOM() {
  settings.quality = parseInt(document.getElementById("rngQuality").value, 10) || 92;
  settings.raw_mode = document.getElementById("selRawMode").value;
  settings.resize_preset = document.getElementById("selResize").value;
  settings.svg_mode = document.getElementById("selSvgMode").value;
  settings.bg_color = document.getElementById("selBgColor").value;
  settings.dest_mode = document.getElementById("selDestMode").value;
  settings.lossless = document.getElementById("chkLossless").checked;
  settings.merge_pdf = document.getElementById("chkMergePdf").checked;
  settings.overwrite = document.getElementById("chkOverwrite").checked;
  settings.auto_check_updates = document.getElementById("chkAutoUpdate").checked;
}

function persistSettings() {
  if (!window.pywebview?.api) return;
  window.pywebview.api.save_settings({
    ...settings,
    active_category: activeCategory,
    targets_by_category: targetsByCategory,
    auto_convert: instantMode,
    always_on_top: pinTop,
  });
}

function setStatus(msg) {
  document.getElementById("dockStatus").textContent = msg;
}

function escapeHtml(s) {
  return String(s || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}
