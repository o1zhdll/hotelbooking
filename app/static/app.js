// ---------- Утилиты ----------
const $ = (id) => document.getElementById(id);
const money = (v) => Number(v).toLocaleString(currentLang() === "en" ? "en-US" : "ru-RU") + " ₸";
const escapeHtml = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

function save(key, value) {
  try { localStorage.setItem(key, value); } catch (e) { /* хранилище недоступно */ }
}

// Последние загруженные данные: нужны, чтобы перерисовать страницу при смене языка без запроса к серверу
const state = { options: null, rooms: [], bookings: [], notifications: [], lastQuote: null };

// ---------- Тема ----------
function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("themeLabel").textContent = t(theme === "dark" ? "theme.dark" : "theme.light");
  save("theme", theme);
}

$("themeToggle").addEventListener("click", () => {
  applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
});

// ---------- Язык ----------
function applyLang(lang) {
  document.documentElement.lang = lang;
  save("lang", lang);
  translateStatic();
  applyTheme(document.documentElement.dataset.theme);
  renderOptions();
  renderAll();
  if (state.lastQuote) renderQuote(state.lastQuote);
}

document.querySelectorAll("[data-lang]").forEach((btn) =>
  btn.addEventListener("click", () => applyLang(btn.dataset.lang))
);

// ---------- API ----------
async function api(path, options = {}) {
  const response = await fetch(path, { headers: { "Content-Type": "application/json" }, ...options });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map((d) => d.msg).join("; ")
      : data.detail || response.statusText;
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
  toastTimer = setTimeout(() => el.classList.add("hidden"), 3500);
}

async function run(action, successKey) {
  try {
    const result = await action();
    if (successKey) toast(t(successKey));
    await refresh();
    return result;
  } catch (err) {
    toast(err.message, true);
  }
}

// ---------- Отрисовка ----------
function renderOptions() {
  if (!state.options) return;
  const strategy = $("strategySelect");
  const selected = strategy.value || "dynamic";
  strategy.innerHTML = state.options.pricing_strategies
    .map((s) => `<option value="${s}">${t("tariff." + s)}</option>`)
    .join("");
  strategy.value = selected;

  const checked = new Set([...document.querySelectorAll("input[name=extras]:checked")].map((i) => i.value));
  $("extras").innerHTML = state.options.extras
    .map(
      (x) => `<label><input type="checkbox" name="extras" value="${x}" ${checked.has(x) ? "checked" : ""}>
        ${t("extra." + x)}</label>`
    )
    .join("");
}

function renderRooms(rooms) {
  $("rooms").innerHTML = rooms.length
    ? rooms
        .map(
          (r) => `<div class="item">
            <div><strong>№${escapeHtml(r.number)}</strong> · ${r.type}
              <div class="meta">${t("rooms.upTo", { n: r.capacity })} · ${money(r.base_rate)}${t("rooms.perNight")}
                · ${r.amenities.join(", ")}</div>
            </div>
          </div>`
        )
        .join("")
    : `<div class="empty">${t("rooms.empty")}</div>`;

  const select = $("roomSelect");
  const selected = select.value;
  select.innerHTML = rooms
    .map((r) => `<option value="${r.id}">${t("rooms.option", { number: escapeHtml(r.number), type: r.type, n: r.capacity })}</option>`)
    .join("");
  if (selected) select.value = selected;
}

function bookingActions(b) {
  const buttons = {
    pending: [
      ["pay-kaspi", "bookings.payKaspi"],
      ["pay-globalpay", "bookings.payGlobal"],
      ["cancel", "bookings.cancel", "danger"],
    ],
    confirmed: [
      ["check-in", "bookings.checkIn"],
      ["cancel", "bookings.cancel", "danger"],
    ],
    checked_in: [["check-out", "bookings.checkOut"]],
  }[b.status] || [];
  return buttons
    .map(([act, key, cls]) => `<button class="small ${cls || "ghost"}" data-id="${b.id}" data-act="${act}">${t(key)}</button>`)
    .join("");
}

function renderBookings(bookings) {
  $("bookings").innerHTML = bookings.length
    ? bookings
        .slice()
        .reverse()
        .map(
          (b) => `<div class="item">
            <div>
              <strong>#${b.id}</strong> · ${t("bookings.room")} ${b.room_id} · ${escapeHtml(b.guest_name)}
              <span class="badge ${b.status}">${t("status." + b.status)}</span>
              <div class="meta">${b.check_in} → ${b.check_out} (${b.nights} ${t("bookings.nights")}) ·
                ${b.guests_count} ${t("bookings.guests")} · <strong>${money(b.total_price)}</strong>
                ${b.payment_reference ? " · " + escapeHtml(b.payment_reference) : ""}</div>
            </div>
            <div class="actions">${bookingActions(b)}</div>
          </div>`
        )
        .join("")
    : `<div class="empty">${t("bookings.empty")}</div>`;
}

function renderNotifications(items) {
  $("notifications").innerHTML = items.length
    ? items
        .slice()
        .reverse()
        .slice(0, 20)
        .map(
          (n) => `<div class="item"><div>${n.channel === "sms" ? "📱" : "✉️"} ${escapeHtml(n.message)}
            <div class="meta">${n.channel} → ${escapeHtml(n.recipient)} · ${n.event}</div></div></div>`
        )
        .join("")
    : `<div class="empty">${t("notifications.empty")}</div>`;
}

function renderQuote(q) {
  const box = $("quote");
  box.innerHTML = `${t("booking.total")}: <strong>${money(q.total)}</strong>
    <ul>${q.breakdown.map((line) => `<li>${escapeHtml(line)}</li>`).join("")}</ul>`;
  box.classList.remove("hidden");
}

function renderAll() {
  renderRooms(state.rooms);
  renderBookings(state.bookings);
  renderNotifications(state.notifications);
}

async function refresh() {
  [state.rooms, state.bookings, state.notifications] = await Promise.all([
    api("/rooms"),
    api("/bookings"),
    api("/notifications"),
  ]);
  renderAll();
}

// ---------- Формы ----------
$("roomForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const form = new FormData(e.target);
  run(
    () => post("/rooms", { type: form.get("type"), number: form.get("number"), base_rate: Number(form.get("base_rate")) }),
    "rooms.added"
  ).then(() => e.target.reset());
});

$("seedBtn").addEventListener("click", async () => {
  const demo = [
    { type: "standard", number: "101", base_rate: 20000 },
    { type: "standard", number: "102", base_rate: 20000 },
    { type: "deluxe", number: "201", base_rate: 35000 },
    { type: "suite", number: "301", base_rate: 60000 },
  ];
  let added = 0;
  for (const room of demo) {
    try { await post("/rooms", room); added++; } catch (e) { /* уже есть */ }
  }
  toast(added ? t("rooms.seeded", { n: added }) : t("rooms.alreadySeeded"));
  refresh();
});

function bookingPayload() {
  const form = new FormData($("bookingForm"));
  return {
    room_id: Number(form.get("room_id")),
    guest: { full_name: form.get("full_name"), email: form.get("email"), phone: form.get("phone") },
    check_in: form.get("check_in"),
    check_out: form.get("check_out"),
    guests_count: Number(form.get("guests_count")),
    extras: form.getAll("extras"),
    pricing_strategy: form.get("pricing_strategy"),
  };
}

$("quoteBtn").addEventListener("click", async () => {
  try {
    state.lastQuote = await post("/bookings/quote", bookingPayload());
    renderQuote(state.lastQuote);
  } catch (err) {
    toast(err.message, true);
  }
});

$("bookingForm").addEventListener("submit", (e) => {
  e.preventDefault();
  run(() => post("/bookings", bookingPayload()), "booking.created").then(() => {
    state.lastQuote = null;
    $("quote").classList.add("hidden");
  });
});

$("bookings").addEventListener("click", (e) => {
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
  run(actions[act], "bookings.done");
});

// ---------- Старт ----------
async function init() {
  translateStatic();
  applyTheme(document.documentElement.dataset.theme);

  const iso = (d) => d.toISOString().slice(0, 10);
  const day = 24 * 60 * 60 * 1000;
  const form = $("bookingForm");
  form.check_in.value = iso(new Date(Date.now() + day));
  form.check_out.value = iso(new Date(Date.now() + 3 * day));

  state.options = await api("/options");
  renderOptions();
  await refresh();
}

init().catch((err) => toast(err.message, true));
