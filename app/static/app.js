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
const prettyDate = (iso, withYear = false) =>
  new Date(iso + "T00:00:00").toLocaleDateString(locale(), {
    day: "numeric",
    month: "long",
    ...(withYear ? { year: "numeric" } : {}),
  });

function save(key, value) {
  try { localStorage.setItem(key, value); } catch (e) { /* хранилище недоступно */ }
}

// Последние данные с сервера: нужны, чтобы перерисовать страницу при смене языка без запросов
const state = {
  options: null,
  categories: [],
  today: null,       // занятость на сегодня
  forDates: null,    // занятость на выбранные даты
  bookings: [],
  notifications: [],
  selected: null,    // выбранная категория
  quote: null,
  quoteError: null,
};

// ---------- Тема и язык ----------
function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("themeLabel").textContent = t(theme === "dark" ? "theme.dark" : "theme.light");
  save("theme", theme);
}

$("themeToggle").addEventListener("click", () => {
  applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
});

function applyLang(lang) {
  document.documentElement.lang = lang;
  save("lang", lang);
  translateStatic();
  applyTheme(document.documentElement.dataset.theme);
  renderAll();
}

document.querySelectorAll("[data-lang]").forEach((btn) => btn.addEventListener("click", () => applyLang(btn.dataset.lang)));

// ---------- API ----------
async function api(path, options = {}) {
  const response = await fetch(path, { headers: { "Content-Type": "application/json" }, ...options });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join("; ") : data.detail || response.statusText;
    throw new Error(detail);
  }
  return data;
}

const post = (path, body) => api(path, { method: "POST", body: JSON.stringify(body || {}) });

let toastTimer;
function toast(message, isError = false) {
  const el = $("toast");
  el.textContent = message;
  el.className = "toast" + (isError ? " error" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 4000);
}

// ---------- Форма ----------
const form = $("bookingForm");
const formValue = (name) => form.elements[name].value;
const stayType = () => form.querySelector("input[name=stay_type]:checked").value;
const guestsCount = () => Math.max(1, Number(formValue("guests_count")) || 1);

function payload() {
  return {
    room_type: state.selected,
    stay_type: stayType(),
    guest: {
      full_name: formValue("full_name").trim(),
      email: formValue("email").trim(),
      phone: formValue("phone").replace(/[\s\-()]/g, ""),
    },
    check_in: formValue("check_in"),
    check_out: formValue("check_out"),
    guests_count: guestsCount(),
    extras: [...form.querySelectorAll("input[name=extras]:checked")].map((i) => i.value),
  };
}

const guestFilled = () => {
  const p = payload().guest;
  return p.full_name.length >= 2 && p.email.includes("@") && p.phone.length >= 10;
};

// ---------- Отрисовка ----------
function renderToday() {
  const o = state.today;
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

function renderCategories() {
  const free = Object.fromEntries((state.forDates?.categories || []).map((c) => [c.type, c.free]));
  const isDay = stayType() === "day";
  const guests = guestsCount();
  $("categories").innerHTML = state.categories
    .map((c) => {
      const left = free[c.type];
      const tooSmall = guests > c.capacity;
      const soldOut = left === 0;
      const disabled = tooSmall || soldOut;
      const status = tooSmall
        ? `<span class="tag muted">${t("cat.tooSmall", { n: guests })}</span>`
        : soldOut
          ? `<span class="tag danger">${t("cat.none")}</span>`
          : left !== undefined
            ? `<span class="tag ok">${t("cat.left", { n: left })}</span>`
            : "";
      return `<button type="button" class="category ${state.selected === c.type ? "selected" : ""}"
                data-type="${c.type}" ${disabled ? "disabled" : ""}>
        <div class="category-top">
          <span class="category-title">${escapeHtml(c.title)}</span>
          <span class="category-cap">👤 ${t("cat.upTo", { n: c.capacity })}</span>
        </div>
        <p class="category-desc">${t("cat." + c.type)}</p>
        <div class="category-price">${money(isDay ? c.day_rate : c.night_rate)}
          <small>${t(isDay ? "per.day" : "per.night")}</small></div>
        ${status}
      </button>`;
    })
    .join("");
}

function renderExtras() {
  if (!state.options) return;
  const checked = new Set([...form.querySelectorAll("input[name=extras]:checked")].map((i) => i.value));
  $("extras").innerHTML = state.options.extras
    .map((x) => `<label><input type="checkbox" name="extras" value="${x}" ${checked.has(x) ? "checked" : ""}> ${t("extra." + x)}</label>`)
    .join("");
}

function renderSummary() {
  const box = $("summary");
  const btn = $("bookBtn");
  btn.disabled = true;
  if (!state.selected) {
    box.innerHTML = `<span class="muted">${t("booking.pickCategory")}</span>`;
    return;
  }
  if (state.quoteError) {
    box.innerHTML = `<span class="error-text">${escapeHtml(state.quoteError)}</span>`;
    return;
  }
  if (!state.quote) {
    box.innerHTML = "…";
    return;
  }
  const nights = Math.round((new Date(formValue("check_out")) - new Date(formValue("check_in"))) / 86400000);
  const unit = t(stayType() === "day" ? "unit.day" : "unit.night");
  box.innerHTML = `<div class="muted">${t("booking.total", { n: nights, unit })}</div>
    <div class="total">${money(state.quote.total)}</div>`;
  btn.disabled = !guestFilled();
  if (!guestFilled()) box.innerHTML += `<div class="muted small">${t("booking.fillGuest")}</div>`;
}

function bookingActions(b) {
  const buttons = {
    pending: [["pay-kaspi", "bookings.payKaspi", "primary"], ["pay-globalpay", "bookings.payGlobal"], ["cancel", "bookings.cancel", "danger"]],
    confirmed: [["check-in", "bookings.checkIn"], ["cancel", "bookings.cancel", "danger"]],
    checked_in: [["check-out", "bookings.checkOut"]],
  }[b.status] || [];
  return buttons
    .map(([act, key, cls]) => `<button class="small ${cls || "ghost"}" data-id="${b.id}" data-act="${act}">${t(key)}</button>`)
    .join("");
}

function renderBookings() {
  const titles = Object.fromEntries(state.categories.map((c) => [c.type, c.title]));
  const list = state.bookings.slice().reverse();
  $("bookings").innerHTML = list.length
    ? list
        .map(
          (b) => `<div class="item booking">
            <div class="booking-main">
              <div class="booking-title">
                <strong>${escapeHtml(titles[b.room_type] || b.room_type)}</strong>
                <span class="muted">· ${t(b.stay_type === "day" ? "stay.day" : "stay.night")} · #${b.id}</span>
                <span class="badge ${b.status}">${t("status." + b.status)}</span>
              </div>
              <div class="meta">${prettyDate(b.check_in)}, ${b.check_in_time} → ${prettyDate(b.check_out)}, ${b.check_out_time}
                · ${b.guests_count} ${t("bookings.guests")} · <b>${money(b.total_price)}</b></div>
              <div class="room-line ${b.room_number ? "has-room" : ""}">
                ${b.room_number ? "🔑 " + t("bookings.room", { n: b.room_number }) : "⏳ " + t("bookings.roomPending")}
              </div>
            </div>
            <div class="actions">${bookingActions(b)}</div>
          </div>`
        )
        .join("")
    : `<div class="empty">${t("bookings.empty")}</div>`;
}

// Текст уведомления собираем на клиенте, чтобы он был на выбранном языке
function notificationText(n) {
  const key = "event." + n.event;
  return I18N.ru[key] ? t(key, { id: n.booking_id, room: n.room || "—" }) : n.message;
}

function renderNotifications() {
  const items = state.notifications.slice().reverse().slice(0, 20);
  $("notifications").innerHTML = items.length
    ? items
        .map(
          (n) => `<div class="item"><div>${n.channel === "sms" ? "📱" : "✉️"} ${escapeHtml(notificationText(n))}
            <div class="meta">${n.channel} → ${escapeHtml(n.recipient)}</div></div></div>`
        )
        .join("")
    : `<div class="empty">${t("notifications.empty")}</div>`;
}

function renderAll() {
  renderToday();
  renderCategories();
  renderExtras();
  renderSummary();
  renderBookings();
  renderNotifications();
}

// ---------- Загрузка данных ----------
async function loadAvailability() {
  const ci = formValue("check_in");
  const co = formValue("check_out");
  state.forDates = ci && co && co > ci ? await api(`/occupancy?check_in=${ci}&check_out=${co}`).catch(() => null) : null;
  const free = state.forDates?.categories.find((c) => c.type === state.selected)?.free;
  const cat = state.categories.find((c) => c.type === state.selected);
  if (free === 0 || (cat && guestsCount() > cat.capacity)) state.selected = null;
  renderCategories();
}

let quoteTimer;
function updateQuote() {
  clearTimeout(quoteTimer);
  state.quote = null;
  state.quoteError = null;
  renderSummary();
  if (!state.selected) return;
  quoteTimer = setTimeout(async () => {
    const body = payload();
    // для расчёта цены данные гостя не важны, подставляем заглушку, если поля ещё пустые
    if (!guestFilled()) body.guest = { full_name: "Guest", email: "guest@example.com", phone: "+77000000000" };
    try {
      state.quote = await post("/bookings/quote", body);
    } catch (err) {
      state.quoteError = err.message;
    }
    renderSummary();
  }, 250);
}

async function refresh() {
  [state.today, state.bookings, state.notifications] = await Promise.all([
    api("/occupancy"),
    api("/bookings"),
    api("/notifications"),
  ]);
  renderToday();
  renderBookings();
  renderNotifications();
  await loadAvailability();
}

// ---------- События ----------
$("categories").addEventListener("click", (e) => {
  const card = e.target.closest("button.category");
  if (!card || card.disabled) return;
  state.selected = card.dataset.type;
  renderCategories();
  updateQuote();
});

const PRICE_FIELDS = new Set(["check_in", "check_out", "guests_count", "stay_type", "extras"]);

form.addEventListener("change", async (e) => {
  if (["check_in", "check_out", "guests_count"].includes(e.target.name)) {
    if (e.target.name === "check_in" && formValue("check_out") <= formValue("check_in")) {
      const next = new Date(formValue("check_in") + "T00:00:00");
      next.setDate(next.getDate() + 1);
      form.elements.check_out.value = isoDate(next);
    }
    await loadAvailability();
  }
  if (e.target.name === "stay_type") renderCategories();
  // Имя, email и телефон на цену не влияют: пересчёт по ним блокировал кнопку
  // ровно в момент клика по «Забронировать» (поле теряет фокус → change)
  if (PRICE_FIELDS.has(e.target.name)) updateQuote();
});
form.addEventListener("input", (e) => {
  if (["full_name", "email", "phone"].includes(e.target.name)) renderSummary();
});

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = $("bookBtn");
  if (btn.disabled) return;
  btn.disabled = true;
  try {
    await post("/bookings", payload());
    toast(t("booking.created"));
    state.selected = null;
    state.quote = null;
    await refresh();
    renderSummary();
    $("bookings").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (err) {
    toast(err.message, true);
    await refresh();
    renderSummary(); // вернуть кнопку в рабочее состояние
  }
});

$("bookings").addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-act]");
  if (!btn) return;
  const { id, act } = btn.dataset;
  const actions = {
    "pay-kaspi": () => post(`/bookings/${id}/pay`, { provider: "kaspi" }),
    "pay-globalpay": () => post(`/bookings/${id}/pay`, { provider: "globalpay" }),
    "check-in": () => post(`/bookings/${id}/check-in`),
    "check-out": () => post(`/bookings/${id}/check-out`),
    cancel: () => post(`/bookings/${id}/cancel`),
  };
  try {
    const booking = await actions[act]();
    toast(act.startsWith("pay") ? t("bookings.paid", { n: booking.room_number }) : t("bookings.done"));
    await refresh();
  } catch (err) {
    toast(err.message, true);
  }
});

// ---------- Старт ----------
async function init() {
  translateStatic();
  applyTheme(document.documentElement.dataset.theme);

  const tomorrow = new Date();
  tomorrow.setDate(tomorrow.getDate() + 1);
  const after = new Date(tomorrow);
  after.setDate(after.getDate() + 2);
  form.elements.check_in.value = isoDate(tomorrow);
  form.elements.check_out.value = isoDate(after);
  form.elements.check_in.min = isoDate(new Date());

  [state.options, state.categories] = await Promise.all([api("/options"), api("/rooms/categories")]);
  renderExtras();
  await refresh();
  renderSummary();
}

init().catch((err) => toast(err.message, true));
