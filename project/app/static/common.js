// Общие функции гостевой страницы и админки.

// ---------- Утилиты ----------
const $ = (id) => document.getElementById(id);
const locale = () => (currentLang() === "en" ? "en-US" : "ru-RU");
const money = (v) => Number(v).toLocaleString(locale()) + " ₸";
const escapeHtml = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const isoDate = (d) => {
  const local = new Date(d.getTime() - d.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 10);
};
const prettyDate = (iso) =>
  new Date(iso + "T00:00:00").toLocaleDateString(locale(), { day: "numeric", month: "long" });
const prettyTime = (isoDateTime) =>
  new Date(isoDateTime).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" });

// Хранилище браузера может быть недоступно (приватный режим и т.п.) — тогда просто не запоминаем
const store = {
  get(key, fallback = null, storage = localStorage) {
    try {
      const raw = storage.getItem(key);
      return raw === null ? fallback : JSON.parse(raw);
    } catch (e) {
      return fallback;
    }
  },
  set(key, value, storage = localStorage) {
    try { storage.setItem(key, JSON.stringify(value)); } catch (e) { /* недоступно */ }
  },
  remove(key, storage = localStorage) {
    try { storage.removeItem(key); } catch (e) { /* недоступно */ }
  },
};

// ---------- Тема и язык ----------
let onLanguageChange = () => {};

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("themeLabel").textContent = t(theme === "dark" ? "theme.dark" : "theme.light");
  try { localStorage.setItem("theme", theme); } catch (e) { /* недоступно */ }
}

function applyLang(lang) {
  document.documentElement.lang = lang;
  try { localStorage.setItem("lang", lang); } catch (e) { /* недоступно */ }
  translateStatic();
  applyTheme(document.documentElement.dataset.theme);
  onLanguageChange();
}

function setupHeader(rerender) {
  onLanguageChange = rerender;
  $("themeToggle").addEventListener("click", () =>
    applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark")
  );
  document.querySelectorAll("[data-lang]").forEach((btn) => btn.addEventListener("click", () => applyLang(btn.dataset.lang)));
  translateStatic();
  applyTheme(document.documentElement.dataset.theme);
}

// ---------- API ----------
class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

async function api(path, { method = "GET", body, headers = {} } = {}) {
  let response;
  try {
    response = await fetch(path, {
      method,
      headers: { "Content-Type": "application/json", ...headers },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (e) {
    throw new ApiError(0, t("error.network"));
  }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join("; ") : data.detail;
    throw new ApiError(response.status, detail || `${response.status} ${response.statusText}`);
  }
  return data;
}

let toastTimer;
function toast(message, isError = false) {
  const el = $("toast");
  el.textContent = message;
  el.className = "toast" + (isError ? " error" : "");
  el.setAttribute("role", isError ? "alert" : "status");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 4500);
}

// ---------- Отрисовка общих элементов ----------
// Текст уведомления собираем на клиенте, чтобы он был на выбранном языке
function notificationText(n) {
  const key = "event." + n.event;
  return I18N.ru[key] ? t(key, { id: n.booking_id, room: n.room || "—" }) : n.message;
}

function renderNotificationList(container, items, { showRecipient = true } = {}) {
  const list = items.slice().reverse().slice(0, 30);
  container.innerHTML = list.length
    ? list
        .map(
          (n) => `<div class="item"><div>${n.channel === "sms" ? "📱" : "✉️"} ${escapeHtml(notificationText(n))}
            ${showRecipient ? `<div class="meta">${n.channel} → ${escapeHtml(n.recipient)}</div>` : ""}</div></div>`
        )
        .join("")
    : `<div class="empty">${t("notifications.empty")}</div>`;
}

// Вопрос перед отменой: для оплаченной брони напоминаем правило возврата
function cancelQuestion(b) {
  const question = t("bookings.cancelConfirm", { id: b.id });
  return b.status === "confirmed" ? `${question}\n${t("bookings.refundRule")}` : question;
}

function statusBadge(status) {
  return `<span class="badge ${escapeHtml(status)}">${t("status." + status)}</span>`;
}

function renderOccupancy(o) {
  if (!o) return;
  $("todayLabel").textContent = t("occ.today", { date: prettyDate(o.check_in) });
  $("todayFree").textContent = o.free;
  $("todayOf").textContent = t("occ.freeOf", { total: o.total });
  $("todayBusy").textContent = o.occupied;
  $("todayFreeShort").textContent = o.free;
  $("todayBar").style.width = (o.total ? (o.occupied / o.total) * 100 : 0) + "%";
  $("todayCats").innerHTML = o.categories
    .map(
      (c) => `<div class="cat-stat">
        <div class="cat-stat-title">${escapeHtml(c.title)}</div>
        <div class="cat-stat-num">${t("occ.cat", { free: `<b>${c.free}</b>`, total: c.total })}</div>
        <div class="bar thin"><div class="bar-fill" style="width:${(c.occupied / c.total) * 100}%"></div></div>
      </div>`
    )
    .join("");
}
