/* Omnix front-end helpers: theme, CSRF fetch, toasts, sidebar, DataTables, notifications */
(function () {
  "use strict";

  const root = document.documentElement;

  function getCookie(name) {
    const match = document.cookie.match(new RegExp("(^|;\\s*)" + name + "=([^;]*)"));
    return match ? decodeURIComponent(match[2]) : null;
  }

  function csrfToken() {
    const input = document.querySelector("input[name=csrfmiddlewaretoken]");
    return (input && input.value) || getCookie("csrftoken") || "";
  }

  window.erpFetch = async function (url, options = {}) {
    const headers = Object.assign({ "X-Requested-With": "XMLHttpRequest" }, options.headers || {});
    if (!["GET", "HEAD", "OPTIONS"].includes((options.method || "GET").toUpperCase())) {
      headers["X-CSRFToken"] = csrfToken();
    }
    if (options.json !== undefined) {
      headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(options.json);
      delete options.json;
    }
    const response = await fetch(url, Object.assign({ credentials: "same-origin", headers }, options));
    const contentType = response.headers.get("content-type") || "";
    const data = contentType.includes("application/json") ? await response.json() : await response.text();
    if (!response.ok) {
      const error = new Error((data && data.detail) || "Request failed");
      error.status = response.status;
      error.data = data;
      throw error;
    }
    return data;
  };

  window.showToast = function (message, variant = "primary") {
    const host = document.getElementById("erp-toast-host");
    if (!host) return;
    const el = document.createElement("div");
    el.className = "toast align-items-center text-bg-" + variant + " border-0";
    el.setAttribute("role", "alert");
    el.innerHTML = '<div class="d-flex"><div class="toast-body"></div><button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button></div>';
    el.querySelector(".toast-body").textContent = message;
    host.appendChild(el);
    const toast = new bootstrap.Toast(el, { delay: 4200 });
    toast.show();
    el.addEventListener("hidden.bs.toast", () => el.remove());
  };

  // Theme toggle: persist in cookie so the server renders the right theme next load.
  function applyTheme(theme) {
    root.setAttribute("data-theme", theme);
    root.setAttribute("data-bs-theme", theme);
    document.cookie = "erp_theme=" + theme + ";path=/;max-age=31536000;SameSite=Lax";
    const icon = document.querySelector("[data-theme-icon]");
    if (icon) icon.className = theme === "dark" ? "bi bi-sun" : "bi bi-moon-stars";
    document.querySelectorAll("[data-theme-opt]").forEach((el) => {
      const active = el.getAttribute("data-theme-opt") === theme;
      el.classList.toggle("active", active);
      el.setAttribute("aria-pressed", active ? "true" : "false");
    });
  }
  window.erpToggleTheme = function () {
    applyTheme(root.getAttribute("data-theme") === "dark" ? "light" : "dark");
    document.dispatchEvent(new CustomEvent("erp:theme-changed", { detail: { theme: root.getAttribute("data-theme") } }));
  };
  window.erpSetTheme = function (theme) {
    if (root.getAttribute("data-theme") === theme) return;
    window.erpToggleTheme();
  };
  applyTheme(root.getAttribute("data-theme") || "light");

  // ===== Show / hide password =====
  document.addEventListener("click", function (event) {
    const button = event.target.closest("[data-password-toggle]");
    if (!button) return;
    const input = document.getElementById(button.getAttribute("data-password-toggle"));
    if (!input) return;
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    button.setAttribute("aria-label", show ? "Hide password" : "Show password");
    button.setAttribute("aria-pressed", show ? "true" : "false");
    const icon = button.querySelector("i");
    if (icon) icon.className = show ? "bi bi-eye-slash" : "bi bi-eye";
  });

  window.erpMoney = function (value, symbol) {
    const n = Number(value || 0);
    return (symbol || "$") + n.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  };

  // ===== Skeleton loading =====
  const SKELETON_MARKUP = [
    '<div class="sk-head">',
    '  <div><span class="sk sk-title"></span><span class="sk sk-sub"></span></div>',
    '  <div class="sk-head-actions"><span class="sk sk-pill"></span><span class="sk sk-pill"></span></div>',
    '</div>',
    '<div class="sk-row">',
    '  <div class="sk-card"><span class="sk sk-label"></span><span class="sk sk-value"></span><span class="sk sk-line short"></span></div>',
    '  <div class="sk-card"><span class="sk sk-label"></span><span class="sk sk-value"></span><span class="sk sk-line short"></span></div>',
    '  <div class="sk-card"><span class="sk sk-label"></span><span class="sk sk-value"></span><span class="sk sk-line short"></span></div>',
    '  <div class="sk-card"><span class="sk sk-label"></span><span class="sk sk-value"></span><span class="sk sk-line short"></span></div>',
    '</div>',
    '<div class="sk-grid">',
    '  <div class="sk-card"><span class="sk sk-label"></span><span class="sk sk-chart"></span></div>',
    '  <div class="sk-card"><span class="sk sk-label"></span><span class="sk sk-list"></span><span class="sk sk-list"></span><span class="sk sk-list"></span><span class="sk sk-list"></span><span class="sk sk-list"></span></div>',
    '</div>',
  ].join("");

  window.erpSkeleton = function () {
    const wrap = document.createElement("div");
    wrap.className = "erp-page-skeleton";
    wrap.setAttribute("aria-hidden", "true");
    wrap.innerHTML = SKELETON_MARKUP;
    return wrap;
  };
  window.erpShowSkeleton = function () {
    const content = document.querySelector(".erp-content");
    if (!content || content.querySelector(".erp-page-skeleton")) return;
    content.appendChild(window.erpSkeleton());
    content.setAttribute("aria-busy", "true");
  };
  window.erpHideSkeleton = function () {
    document.querySelectorAll(".erp-page-skeleton").forEach((el) => el.remove());
    const content = document.querySelector(".erp-content");
    if (content) content.removeAttribute("aria-busy");
  };

  let skeletonTimer = null;
  let skeletonSafety = null;
  function scheduleSkeleton() {
    if (skeletonTimer) return;
    // Short delay: fast pages change at once and never flash a skeleton.
    skeletonTimer = setTimeout(() => {
      window.erpShowSkeleton();
      skeletonSafety = setTimeout(window.erpHideSkeleton, 15000);
    }, 140);
  }
  function cancelSkeleton() {
    clearTimeout(skeletonTimer);
    clearTimeout(skeletonSafety);
    skeletonTimer = null;
    skeletonSafety = null;
  }

  document.addEventListener("click", (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const link = event.target && event.target.closest ? event.target.closest("a[href]") : null;
    if (!link) return;
    if (link.target && link.target !== "_self") return;
    if (link.hasAttribute("download") || link.hasAttribute("data-no-skeleton")) return;
    const rawHref = link.getAttribute("href");
    if (!rawHref || rawHref.startsWith("#") || /^(mailto:|tel:|javascript:)/i.test(rawHref)) return;
    let url;
    try { url = new URL(link.href, window.location.href); } catch (err) { return; }
    if (url.origin !== window.location.origin) return;
    if (url.pathname === window.location.pathname && url.search === window.location.search) return;
    scheduleSkeleton();
  });

  document.addEventListener("submit", (event) => {
    const form = event.target;
    if (!form || form.tagName !== "FORM") return;
    if (form.target && form.target !== "_self") return;
    if (form.hasAttribute("data-no-skeleton")) return;
    // Let page scripts run first; skip forms that cancel navigation (AJAX).
    setTimeout(() => {
      if (!event.defaultPrevented) scheduleSkeleton();
    }, 0);
  });

  window.addEventListener("pageshow", () => { cancelSkeleton(); window.erpHideSkeleton(); });
  window.addEventListener("pagehide", cancelSkeleton);

  // Chart placeholders: show a shimmer until Chart.js has drawn the canvas.
  const chartHosts = document.querySelectorAll(".erp-chart, .erp-chart-sm, .dash-chart, .dash-spark, .erp-hero-chart");
  let chartSkeletonOn = false;
  chartHosts.forEach((host) => {
    if (host.querySelector("canvas")) { host.classList.add("erp-skeleton-chart"); chartSkeletonOn = true; }
  });
  if (chartSkeletonOn) {
    let cleared = false;
    const clearCharts = () => {
      if (cleared) return;
      cleared = true;
      chartHosts.forEach((host) => host.classList.remove("erp-skeleton-chart"));
    };
    document.addEventListener("erp:charts-ready", clearCharts);
    window.addEventListener("load", () => setTimeout(clearCharts, 1200));
    setTimeout(clearCharts, 4000);
  }

  document.addEventListener("DOMContentLoaded", () => {
    // Top bar breadcrumb: show the current page title from the document title.
    const crumb = document.getElementById("erp-crumb-current");
    if (crumb) {
      const title = (document.title || "").split(" · ")[0].trim();
      crumb.textContent = title || "Home";
    }
    // Ctrl/Cmd+K focuses the global search box.
    const search = document.getElementById("erp-search-input");
    if (search) {
      document.addEventListener("keydown", (event) => {
        if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
          event.preventDefault();
          search.focus();
          search.select();
        }
      });
    }

    // Sidebar toggle (mobile): open on toggle, close on backdrop click, outside click, Escape or link click.
    const toggle = document.getElementById("erp-sidebar-toggle");
    const sidebar = document.getElementById("erp-sidebar");
    const backdrop = document.getElementById("erp-sidebar-backdrop");
    if (toggle && sidebar) {
      const setSidebar = (open) => {
        sidebar.classList.toggle("show", open);
        if (backdrop) backdrop.classList.toggle("show", open);
        toggle.setAttribute("aria-expanded", open ? "true" : "false");
        document.body.classList.toggle("erp-sidebar-open", open);
      };
      const closeSidebar = () => {
        if (sidebar.classList.contains("show")) setSidebar(false);
      };
      toggle.addEventListener("click", (event) => {
        event.stopPropagation();
        setSidebar(!sidebar.classList.contains("show"));
      });
      if (backdrop) backdrop.addEventListener("click", closeSidebar);
      document.addEventListener("click", (event) => {
        if (!sidebar.classList.contains("show")) return;
        if (sidebar.contains(event.target) || toggle.contains(event.target)) return;
        closeSidebar();
      });
      document.addEventListener("keydown", (event) => {
        if (event.key === "Escape") closeSidebar();
      });
      sidebar.querySelectorAll("a").forEach((link) => link.addEventListener("click", closeSidebar));
      window.addEventListener("resize", () => {
        if (window.innerWidth >= 992) closeSidebar();
      });
    }

    // Active nav highlight
    const path = window.location.pathname;
    document.querySelectorAll(".erp-nav-link").forEach((link) => {
      const href = link.getAttribute("href");
      if (!href || href === "/") return;
      const appMatch = href.match(/^\/modules\/([^/]+)\/$/);
      const appPrefix = appMatch ? "/" + appMatch[1] + "/" : "/" + href.split("/")[1] + "/";
      if (path.startsWith(href) || path.startsWith(appPrefix)) link.classList.add("active");
    });

    // Client-side table filter on tables marked data-datatable (skip server-paginated tables).
    // simple-datatables v9 exposes simpleDatatables.DataTable; older builds expose DataTable directly.
    const DataTableCtor = window.DataTable || (window.simpleDatatables && window.simpleDatatables.DataTable);
    if (DataTableCtor) {
      document.querySelectorAll("table[data-datatable]").forEach((table) => {
        if (table.hasAttribute("data-server-paginated")) return;
        // Skip tables with no real rows (empty-state row spans all columns).
        const headCells = table.tHead && table.tHead.rows[0] ? table.tHead.rows[0].cells.length : 0;
        const bodyRows = table.tBodies[0] ? Array.from(table.tBodies[0].rows) : [];
        if (!headCells || !bodyRows.length || bodyRows.some((row) => row.cells.length !== headCells)) return;
        try {
          new DataTableCtor(table, {
            perPage: 15,
            perPageSelect: [10, 15, 25, 50, 100],
            searchable: true,
            sortable: true,
            labels: { placeholder: "Filter rows...", perPage: "rows per page", noRows: "No records", noResults: "No matching records" },
          });
        } catch (err) {
          // Table enhancer must never break the rest of the page scripts.
        }
      });
    }

    // Django messages rendered as server-side spans -> toasts
    document.querySelectorAll("[data-toast-item]").forEach((node) => {
      const tags = (node.getAttribute("data-tags") || "info").split(" ").pop();
      const variant = { error: "danger", debug: "secondary", warning: "warning", success: "success", info: "primary" }[tags] || "primary";
      window.showToast(node.getAttribute("data-text") || "", variant);
      node.remove();
    });

    // Global live notifications over Channels WebSocket
    if (window.erpUser && typeof window.erpUser.id === "number" && window.erpUser.id > 0 && "WebSocket" in window) {
      const scheme = window.location.protocol === "https:" ? "wss" : "ws";
      try {
        const socket = new WebSocket(scheme + "://" + window.location.host + "/ws/notifications/");
        socket.onmessage = (event) => {
          try {
            const data = JSON.parse(event.data);
            if (data.type === "notification") {
              const detail = data.message || data.body || "";
              window.showToast(data.title + (detail ? " — " + detail : ""), "primary");
              const badge = document.getElementById("erp-notif-count");
              if (badge) {
                const next = (parseInt(badge.textContent, 10) || 0) + 1;
                badge.textContent = next;
                badge.classList.remove("d-none");
              }
            }
          } catch (err) {
            // ignore
          }
        };
        socket.onerror = () => {};
      } catch (err) {
        // WebSocket unavailable: in-app notifications still work via polling on page load
      }
    }
  });
})();
