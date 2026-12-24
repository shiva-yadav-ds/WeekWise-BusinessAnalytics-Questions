/**
 * IIT Madras BS Degree — BA Week-wise Question Portal
 * Minimal, Fast, Multi-Device Responsive
 */

const WEEKS_DATA = [
  { id: 1, name: "Week-1", pdf: "output/pdf/Business_Analytics_week_1_QP.pdf", size: "2.6 MB" },
  { id: 2, name: "Week-2", pdf: "output/pdf/Business_Analytics_week_2_QP.pdf", size: "2 MB" },
  { id: 3, name: "Week-3", pdf: "output/pdf/Business_Analytics_week_3_QP.pdf", size: "3.7 MB" },
  { id: 4, name: "Week-4", pdf: "output/pdf/Business_Analytics_week_4_QP.pdf", size: "2.2 MB" },
  { id: 5, name: "Week-5", pdf: "output/pdf/Business_Analytics_week_5_QP.pdf", size: "2.1 MB" },
  { id: 6, name: "Week-6", pdf: "output/pdf/Business_Analytics_week_6_QP.pdf", size: "3.4 MB" },
  { id: 7, name: "Week-7", pdf: "output/pdf/Business_Analytics_week_7_QP.pdf", size: "2.3 MB" },
  { id: 8, name: "Week-8", pdf: "output/pdf/Business_Analytics_week_8_QP.pdf", size: "712 KB" },
  { id: 9, name: "Week-9", pdf: "output/pdf/Business_Analytics_week_9_QP.pdf", size: "2.2 MB" },
  { id: 10, name: "Week-10", pdf: "output/pdf/Business_Analytics_week_10_QP.pdf", size: "322 KB" },
  { id: 11, name: "Week-11", pdf: "output/pdf/Business_Analytics_week_11_QP.pdf", size: "670 KB" },
  { id: 12, name: "Week-12", pdf: "output/pdf/Business_Analytics_week_12_QP.pdf", size: "3.5 MB" }
];
const PDF_VERSION = "7487c7df7b7b";
const pdfUrl = week => `${week.pdf}?v=${PDF_VERSION}`;
const ANALYSIS_VERSION = "1";
const ANALYSIS_ICON = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 3v18h18"/><path d="M8 17v-5"/><path d="M13 17V8"/><path d="M18 17V5"/></svg>`;

// App State
let currentWeekId = null;
let isDrawerCollapsed = false;
let readerView = { view: "", topic: "" };   // how the reader shows its week: "" is the exam order, "topics" is topic-wise
let readerWeekId = null;                    // the week in the reader, also while the analysis covers it

// DOM Elements
const appViewport = document.getElementById("appViewport");
const centerGallery = document.getElementById("centerGallery");
const splitView = document.getElementById("splitView");
const leftDrawer = document.getElementById("leftDrawer");
const weeksGrid = document.getElementById("weeksGrid");
const drawerWeeksList = document.getElementById("drawerWeeksList");
const collapsedRailItems = document.getElementById("collapsedRailItems");

const pdfFrame = document.getElementById("pdfFrame");

/**
 * PDF loading: the page downloads the PDF itself so it can show real progress
 * (MB and %), offers Open/Download if the connection is slow, keeps the last few
 * opened weeks in memory so switching back is instant, and shows Open/Download
 * buttons on browsers that cannot display PDFs inside a page (most Android phones).
 * The PDF bytes are passed to the browser's viewer unchanged.
 */
const pdfContainer = document.getElementById("pdfContainer");
const resolvePdf = week => (typeof pdfUrl === "function" ? pdfUrl(week) : week.pdf);
const canShowPdfInline = navigator.pdfViewerEnabled !== false;
const SLOW_PDF_MS = 6000;
const PDF_MEMORY_LIMIT = 3;
const pdfMemory = new Map(); // PDF url -> object URL of the downloaded file
let pdfSlowTimer = null;
let pdfAbort = null;

// Scratch-to-reveal reader (scratch.html): answers stay covered until scratched.
// Set to false to go back to the browser's own PDF viewer.
const USE_SCRATCH_READER = true;
document.body.classList.toggle("reader-on", USE_SCRATCH_READER); // the reader has its own bar

const pdfStatus = document.createElement("div");
pdfStatus.className = "pdf-status";
pdfStatus.hidden = true;
pdfStatus.setAttribute("role", "status");
pdfStatus.setAttribute("aria-live", "polite");
pdfContainer?.appendChild(pdfStatus);

const mb = bytes => (bytes / 1048576).toFixed(bytes < 10485760 ? 1 : 0);

function renderPdfStatus(week, mode) {
  const url = resolvePdf(week);
  const size = week.size ? ` <span class="pdf-status-size">${week.size}</span>` : "";
  const hint = {
    loading: "Large files can take a little while on slow internet.",
    slow: "Slow connection? Open or download the PDF instead. It keeps loading here too.",
    external: "Your browser can't show PDFs inside the page. Open or download it instead."
  }[mode];
  pdfStatus.className = `pdf-status pdf-status--${mode}`;
  pdfStatus.innerHTML = `
    <p class="pdf-status-title">${mode === "external" ? `Week-${week.id} PDF` : `Loading Week-${week.id}`}${size}</p>
    ${mode === "external" ? "" : `
      <div class="pdf-progress" aria-hidden="true"><span class="pdf-progress-bar"></span></div>
      <p class="pdf-progress-text">Starting download…</p>`}
    <p class="pdf-status-hint">${hint}</p>
    ${mode === "loading" ? "" : `
      <div class="pdf-status-actions">
        <a class="btn-primary" href="${url}" target="_blank" rel="noopener">Open PDF</a>
        <a class="btn-minimal" href="${url}" download="${week.pdf.split("/").pop()}">Download</a>
      </div>`}`;
  pdfStatus.hidden = false;
}

function updatePdfProgress(received, total) {
  const bar = pdfStatus.querySelector(".pdf-progress-bar");
  const text = pdfStatus.querySelector(".pdf-progress-text");
  if (!bar || !text) return;
  if (total > 0) {
    const pct = Math.min(99, Math.floor((received / total) * 100));
    bar.style.width = `${pct}%`;
    text.textContent = `${mb(received)} / ${mb(total)} MB · ${pct}%`;
  } else {
    pdfStatus.querySelector(".pdf-progress")?.classList.add("is-indeterminate");
    text.textContent = `${mb(received)} MB downloaded`;
  }
}

function hidePdfStatus() {
  clearTimeout(pdfSlowTimer);
  pdfStatus.hidden = true;
}

function rememberPdf(url, objectUrl) {
  pdfMemory.set(url, objectUrl);
  while (pdfMemory.size > PDF_MEMORY_LIMIT) {
    const [oldUrl, oldObject] = pdfMemory.entries().next().value;
    pdfMemory.delete(oldUrl);
    URL.revokeObjectURL(oldObject);
  }
}

function readerUrlFor(weekId) {
  const { view, topic } = readerView;
  return `scratch.html?week=${weekId}&v=${PDF_VERSION}${view ? `&view=${view}` : ""}${topic ? `&topic=${topic}` : ""}`;
}

// The reader reports here when its filter changes, so that the next week opens in the same view
function readerChanged(view, topic) {
  readerView = { view, topic };
  if (readerWeekId) pdfFrame.dataset.src = readerUrlFor(readerWeekId);
}

async function loadPdf(week) {
  clearTimeout(pdfSlowTimer);
  pdfAbort?.abort();
  const url = resolvePdf(week);

  if (USE_SCRATCH_READER) {
    const readerUrl = readerUrlFor(week.id);
    hidePdfStatus();
    pdfFrame.hidden = false;
    if (pdfFrame.dataset.src === readerUrl) return; // this week is already open
    pdfFrame.dataset.src = readerUrl;
    pdfFrame.src = readerUrl;
    return;
  }

  if (!canShowPdfInline) {
    pdfFrame.removeAttribute("src");
    delete pdfFrame.dataset.src;
    pdfFrame.hidden = true;
    renderPdfStatus(week, "external");
    return;
  }

  if (pdfFrame.dataset.src === url) return; // this week is already open
  pdfFrame.dataset.src = url;
  pdfFrame.hidden = false;

  const show = objectUrl => {
    if (pdfFrame.dataset.src !== url) return; // the user moved to another week meanwhile
    pdfFrame.src = `${objectUrl}#view=FitH&toolbar=1`;
    hidePdfStatus();
  };

  if (pdfMemory.has(url)) {
    // move to the most-recent end, then show instantly
    const objectUrl = pdfMemory.get(url);
    pdfMemory.delete(url);
    pdfMemory.set(url, objectUrl);
    show(objectUrl);
    return;
  }

  pdfFrame.removeAttribute("src"); // don't leave the previous week visible under the loader
  renderPdfStatus(week, "loading");
  let received = 0;
  let total = 0;
  pdfSlowTimer = setTimeout(() => {
    renderPdfStatus(week, "slow");
    updatePdfProgress(received, total);
  }, SLOW_PDF_MS);

  const controller = new AbortController();
  pdfAbort = controller;
  try {
    const response = await fetch(url, { signal: controller.signal });
    if (!response.ok || !response.body) throw new Error(`HTTP ${response.status}`);
    total = Number(response.headers.get("content-length")) || 0;
    const reader = response.body.getReader();
    const chunks = [];
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      chunks.push(value);
      received += value.length;
      updatePdfProgress(received, total);
    }
    const objectUrl = URL.createObjectURL(new Blob(chunks, { type: "application/pdf" }));
    rememberPdf(url, objectUrl);
    show(objectUrl);
  } catch (error) {
    if (controller.signal.aborted) return;
    // Fall back to letting the browser load the file directly.
    if (pdfFrame.dataset.src === url) {
      pdfFrame.src = `${url}#view=FitH&toolbar=1`;
      hidePdfStatus();
    }
  }
}

function stopPdfLoading() {
  pdfAbort?.abort();
  hidePdfStatus();
}
const currentWeekTitle = document.getElementById("currentWeekTitle");

const btnCollapseDrawer = document.getElementById("btnCollapseDrawer");
const btnHeaderHome = document.getElementById("btnHeaderHome");
const btnPdfHome = document.getElementById("btnPdfHome");

const btnDownloadPdf = document.getElementById("btnDownloadPdf");
const btnFullscreenPdf = document.getElementById("btnFullscreenPdf");
const subjectLinks = document.getElementById("subjectLinks");
const subjectScrollPrev = document.getElementById("subjectScrollPrev");
const subjectScrollNext = document.getElementById("subjectScrollNext");

/**
 * Initialize Portal
 */
function init() {
  renderCenterGallery();
  renderDrawerWeeksList();
  renderCollapsedRail();
  attachEventListeners();

  // Check URL query parameters (e.g. ?week=1)
  const params = new URLSearchParams(window.location.search);
  const weekParam = params.get("week");
  if (params.get("view") === "analysis") {
    openAnalysis(weekParam);
  } else if (weekParam) {
    const weekId = parseInt(weekParam, 10);
    if (!isNaN(weekId) && WEEKS_DATA.some(w => w.id === weekId)) {
      const topic = params.get("topic") ?? "";
      selectWeek(weekId, params.get("view") === "topics" ? { view: "topics", topic: /^[a-z0-9-]+$/.test(topic) ? topic : "" } : undefined);
    }
  }
}

/**
 * Render Centered Week Cards (6 Left, 6 Right List, no duplicate titles)
 */
function renderCenterGallery() {
  // Links and their text are rendered in HTML so they work without JavaScript.
  weeksGrid.querySelectorAll("a[data-week-id]").forEach(card => {
    card.addEventListener("click", event => {
      // Preserve normal new-tab behavior and the dedicated week overview URL.
      if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      selectWeek(Number(card.dataset.weekId));
    });
  });
}

/**
 * Render Clean Weeks List in Drawer (Week-1 to Week-7 buttons)
 */
function renderDrawerWeeksList() {
  drawerWeeksList.innerHTML = "";
  WEEKS_DATA.forEach(week => {
    const btn = document.createElement("button");
    btn.className = `week-nav-btn ${week.id === currentWeekId ? "active" : ""}`;
    btn.setAttribute("data-nav-week-id", week.id);
    btn.innerHTML = `
      <span>Week-${week.id}</span>
      <span class="week-nav-arrow">→</span>
    `;
    btn.addEventListener("click", () => {
      selectWeek(week.id);
      // On mobile / tablet screens, collapse drawer after picking a week so PDF is immediately visible
      if (window.innerWidth <= 768) {
        toggleDrawer(true);
      }
    });
    drawerWeeksList.appendChild(btn);
  });

  const analysisBtn = document.createElement("button");
  analysisBtn.className = "week-nav-btn";
  analysisBtn.setAttribute("data-nav-analysis", "");
  analysisBtn.innerHTML = `<span class="week-nav-icon">${ANALYSIS_ICON}Question Analysis</span>`;
  analysisBtn.addEventListener("click", () => openAnalysis());
  drawerWeeksList.appendChild(analysisBtn);
}

/**
 * Render Collapsed Rail (5-space slim vertical rail)
 */
function renderCollapsedRail() {
  collapsedRailItems.innerHTML = "";

  // Expand Button
  const expandBtn = document.createElement("button");
  expandBtn.className = "rail-btn";
  expandBtn.title = "Expand Weeks Sidebar";
  expandBtn.setAttribute("aria-label", "Expand weeks sidebar");
  expandBtn.innerHTML = `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect width="18" height="18" x="3" y="3" rx="2"/><path d="M9 3v18"/><path d="m13 9 3 3-3 3"/></svg>`;
  expandBtn.addEventListener("click", () => toggleDrawer(false));
  collapsedRailItems.appendChild(expandBtn);

  // Home Button
  const homeBtn = document.createElement("button");
  homeBtn.className = "rail-btn";
  homeBtn.title = "Return to All Weeks";
  homeBtn.innerHTML = `⌂`;
  homeBtn.addEventListener("click", returnToCenter);
  collapsedRailItems.appendChild(homeBtn);

  const divider = document.createElement("div");
  divider.className = "rail-divider";
  collapsedRailItems.appendChild(divider);

  // Vertical stacked week buttons: W1, W2, ..., W7
  WEEKS_DATA.forEach(week => {
    const btn = document.createElement("button");
    btn.className = `rail-btn ${week.id === currentWeekId ? "active" : ""}`;
    btn.setAttribute("data-rail-week-id", week.id);
    btn.title = `Week-${week.id}`;
    btn.textContent = `W${week.id}`;
    btn.addEventListener("click", () => selectWeek(week.id));
    collapsedRailItems.appendChild(btn);
  });

  const analysisBtn = document.createElement("button");
  analysisBtn.className = "rail-btn";
  analysisBtn.setAttribute("data-nav-analysis", "");
  analysisBtn.title = "Question Analysis";
  analysisBtn.setAttribute("aria-label", "Question Analysis");
  analysisBtn.innerHTML = ANALYSIS_ICON;
  analysisBtn.addEventListener("click", () => openAnalysis());
  collapsedRailItems.appendChild(analysisBtn);
}

// Show the weeks sidebar with the stage next to it
function openSplitView() {
  // Reclaim vertical screen space: hide main top-header in PDF mode
  document.body.classList.add("pdf-active");
  appViewport.classList.add("state-split");

  // On mobile / tablet devices (<= 768px), direct open PDF immediately without blocking drawer!
  if (window.innerWidth <= 768) {
    toggleDrawer(true);
  } else {
    // On desktop, keep drawer open or maintain user preference
    if (isDrawerCollapsed) {
      toggleDrawer(false);
    }
  }
}

/**
 * Select and Open a Week (Maximizes vertical height upwards)
 * `reading` ({ view, topic }) opens it topic-wise; without it the reader keeps its view and shows all topics of a new week.
 */
function selectWeek(weekId, reading) {
  const week = WEEKS_DATA.find(w => w.id === weekId);
  if (!week) return;

  currentWeekId = weekId;
  if (reading) readerView = { ...reading };
  else if (weekId !== readerWeekId) readerView.topic = "";
  readerWeekId = weekId;
  openSplitView();
  showAnalysis(false);

  // Update PDF viewer
  loadPdf(week);
  currentWeekTitle.textContent = `Week-${week.id}`;
  pdfFrame.title = `IITM BA Week ${week.id} questions and answer key`;

  // Update active state in Drawer buttons
  document.querySelectorAll("[data-nav-week-id]").forEach(btn => {
    const id = parseInt(btn.getAttribute("data-nav-week-id"), 10);
    btn.classList.toggle("active", id === weekId);
  });

  // Update active state in Rail buttons
  document.querySelectorAll("[data-rail-week-id]").forEach(btn => {
    const id = parseInt(btn.getAttribute("data-rail-week-id"), 10);
    btn.classList.toggle("active", id === weekId);
  });
}

/**
 * Question Analysis (analysis.js and analysis.css, fetched when it is opened first)
 */
const analysisView = document.getElementById("analysisView");
let analysisReady = null;

function showAnalysis(on) {
  analysisView.hidden = !on;
  pdfContainer.classList.toggle("is-covered", on);
  document.querySelectorAll("[data-nav-analysis]").forEach(btn => btn.classList.toggle("active", on));
}

function openAnalysis(week) {
  currentWeekId = null;
  document.querySelectorAll("[data-nav-week-id], [data-rail-week-id]").forEach(btn => btn.classList.remove("active"));
  openSplitView();
  showAnalysis(true);
  analysisReady ??= Promise.all([
    new Promise((done, fail) => document.head.append(Object.assign(document.createElement("link"), { rel: "stylesheet", href: `analysis.css?v=${ANALYSIS_VERSION}`, onload: done, onerror: fail }))),
    import(`./analysis.js?v=${ANALYSIS_VERSION}`)
  ]).then(([, page]) => page.createAnalysis(analysisView, { openQuestions: (weekId, topic) => selectWeek(weekId, { view: "topics", topic }), goHome: returnToCenter }));
  analysisReady.then(page => page.show(week === undefined ? undefined : Number(week) || 0)).catch(() => {
    analysisReady = null;
    analysisView.textContent = "The analysis could not be loaded. Please check the connection and open it again.";
  });
}

/**
 * Collapse or Expand Drawer (5-space slim rail)
 */
function toggleDrawer(forceCollapse) {
  if (typeof forceCollapse === "boolean") {
    isDrawerCollapsed = forceCollapse;
  } else {
    isDrawerCollapsed = !isDrawerCollapsed;
  }

  leftDrawer.classList.toggle("collapsed", isDrawerCollapsed);
}

/**
 * Return to Central View (All Weeks)
 */
function returnToCenter() {
  document.body.classList.remove("pdf-active");
  appViewport.classList.remove("state-split");
  currentWeekId = null;
  readerWeekId = null;
  readerView = { view: "", topic: "" };
  showAnalysis(false);
  pdfFrame.removeAttribute("src");
  delete pdfFrame.dataset.src;
  stopPdfLoading();

  // Reset active classes
  document.querySelectorAll("[data-nav-week-id]").forEach(btn => btn.classList.remove("active"));
  document.querySelectorAll("[data-rail-week-id]").forEach(btn => btn.classList.remove("active"));
}

/**
 * Attach UI Event Listeners
 */
function attachEventListeners() {
  const scrollSubjects = direction => {
    if (!subjectLinks) return;
    const distance = Math.max(240, Math.round(subjectLinks.clientWidth * 0.72));
    subjectLinks.scrollBy({ left: direction * distance, behavior: "smooth" });
  };

  subjectScrollPrev?.addEventListener("click", () => scrollSubjects(-1));
  subjectScrollNext?.addEventListener("click", () => scrollSubjects(1));

  // Disable the carousel arrows when there is nothing more to scroll to.
  const syncSubjectArrows = () => {
    if (!subjectLinks) return;
    const max = subjectLinks.scrollWidth - subjectLinks.clientWidth - 2;
    if (subjectScrollPrev) subjectScrollPrev.disabled = subjectLinks.scrollLeft <= 2;
    if (subjectScrollNext) subjectScrollNext.disabled = subjectLinks.scrollLeft >= max;
  };
  subjectLinks?.addEventListener("scroll", syncSubjectArrows, { passive: true });
  window.addEventListener("resize", syncSubjectArrows);
  syncSubjectArrows();

  // Collapse button inside drawer
  if (btnCollapseDrawer) {
    btnCollapseDrawer.addEventListener("click", () => toggleDrawer(true));
  }

  // Top header button to return home
  if (btnHeaderHome) {
    btnHeaderHome.addEventListener("click", returnToCenter);
  }

  // PDF toolbar buttons
  if (btnPdfHome) {
    btnPdfHome.addEventListener("click", returnToCenter);
  }

  // PDF Action Controls
  if (btnDownloadPdf) {
    btnDownloadPdf.addEventListener("click", () => {
      const week = WEEKS_DATA.find(w => w.id === currentWeekId);
      if (!week) return;
      const a = document.createElement("a");
      a.href = pdfUrl(week);
      a.download = week.pdf.split("/").pop();
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
    });
  }

  if (btnFullscreenPdf) {
    btnFullscreenPdf.addEventListener("click", () => {
      const container = document.getElementById("pdfContainer");
      if (!document.fullscreenElement) {
        container.requestFullscreen().catch(err => {
          alert(`Error attempting to enable full-screen mode: ${err.message}`);
        });
      } else {
        document.exitFullscreen();
      }
    });
  }

  // Keyboard navigation shortcuts
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (appViewport.classList.contains("state-split")) {
        returnToCenter();
      }
    }
    if (e.key === "[") {
      if (appViewport.classList.contains("state-split")) {
        toggleDrawer();
      }
    }
  });
}

// Boot up
document.addEventListener("DOMContentLoaded", init);

// The PDF reader's library is fetched quietly while a week is being chosen, so the week opens sooner.
// Not when the browser asks to save data.
function warmReader() {
  if (!USE_SCRATCH_READER || navigator.connection?.saveData || pdfFrame.dataset.src) return;
  for (const file of ["pdf.min.mjs", "pdf.worker.min.mjs"]) {
    fetch(`https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38/legacy/build/${file}`, { priority: "low" }).then(answer => answer.blob()).catch(() => {});
  }
}
window.addEventListener("load", () => setTimeout(warmReader, 300));
