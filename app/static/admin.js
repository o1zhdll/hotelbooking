// Админ-панель: вход по паролю, все брони, заселение/выселение, уведомления.
// Токен хранится в sessionStorage: закрыл вкладку — нужно войти заново.

const TOKEN_KEY = "adminToken";

const state = {
  token: store.get(TOKEN_KEY, null, sessionStorage),
  categories: [],
  occupancy: null,
  bookings: [],
  notifications: [],
};

const asAdmin = () => ({ Authorization: `Bearer ${state.token}` });

function showDashboard(loggedIn) {
  $("loginCard").classList.toggle("hidden", loggedIn);
  $("dashboard").classList.toggle("hidden", !loggedIn);
  $("logoutBtn").classList.toggle("hidden", !loggedIn);
}

function logout(message) {
  state.token = null;
  store.remove(TOKEN_KEY, sessionStorage);
  // Контакты гостей не должны оставаться на странице после выхода
  state.bookings = [];
  state.notifications = [];
  renderRows();
  renderNotificationList($("notifications"), []);
  showDashboard(false);
  if (message) toast(message, true);
}

async function adminApi(path, options = {}) {
  try {
    return await api(path, { ...options, headers: asAdmin() });
  } catch (err) {
    if (err.status === 401) logout(t("admin.sessionExpired"));
    throw err;
  }
}

// ---------- Отрисовка ----------
function actionsFor(b) {
  const list =
    b.status === "confirmed"
      ? [["check-in", "bookings.checkIn", "primary"], ["cancel", "bookings.cancel", "danger"]]
      : b.status === "checked_in"
        ? [["check-out", "bookings.checkOut", "primary"]]
        : b.status === "pending"
          ? [["cancel", "bookings.cancel", "danger"]]
          : [];
  return list
    .map(([act, key, cls]) => `<button class="small ${cls}" data-id="${b.id}" data-act="${act}">${t(key)}</button>`)
    .join(" ");
}

function renderRows() {
  const titles = Object.fromEntries(state.categories.map((c) => [c.type, c.title]));
  const query = $("search").value.trim().toLowerCase();
  const status = $("statusFilter").value;
  const rows = state.bookings
    .filter((b) => !status || b.status === status)
    .filter(
      (b) =>
        !query ||
        [b.guest_name, b.guest_email, b.guest_phone, String(b.id), b.room_number || ""].some((v) =>
          v.toLowerCase().includes(query)
        )
    )
    .sort((a, b) => b.id - a.id);
  $("bookingRows").innerHTML = rows.length
    ? rows
        .map(
          (b) => `<tr>
            <td>${b.id}</td>
            <td><b>${escapeHtml(b.guest_name)}</b><div class="meta">${escapeHtml(b.guest_phone)} · ${escapeHtml(b.guest_email)}</div></td>
            <td>${escapeHtml(titles[b.room_type] || b.room_type)}<div class="meta">${t(b.stay_type === "day" ? "stay.day" : "stay.night")} · ${b.guests_count} ${t("bookings.guests")}</div></td>
            <td>${b.room_number ? `<b>${escapeHtml(b.room_number)}</b>` : `<span class="muted">—</span>`}</td>
            <td>${prettyDate(b.check_in)} → ${prettyDate(b.check_out)}<div class="meta">${b.check_in_time} → ${b.check_out_time}</div></td>
            <td>${statusBadge(b.status)}${
              b.status === "pending" && b.payment_deadline
                ? `<div class="meta">${t("admin.payUntil", { time: prettyTime(b.payment_deadline) })}</div>`
                : b.refund_reference
                  ? `<div class="meta">${t("admin.refunded")}</div>`
                  : ""
            }</td>
            <td>${money(b.total_price)}</td>
            <td class="row-actions">${actionsFor(b)}</td>
          </tr>`
        )
        .join("")
    : `<tr><td colspan="8" class="empty">${t("admin.noBookings")}</td></tr>`;
}

function renderAll() {
  renderOccupancy(state.occupancy);
  renderRows();
  renderNotificationList($("notifications"), state.notifications);
}

async function refresh() {
  if (!state.token) return;
  try {
    [state.occupancy, state.bookings, state.notifications] = await Promise.all([
      api("/occupancy"),
      adminApi("/bookings"),
      adminApi("/notifications"),
    ]);
    renderAll();
  } catch (err) {
    if (err.status !== 401) toast(err.message, true);
  }
}

// ---------- События ----------
$("loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const password = e.target.elements.password.value;
  try {
    const { token } = await api("/admin/login", { method: "POST", body: { password } });
    state.token = token;
    store.set(TOKEN_KEY, token, sessionStorage);
    e.target.reset();
    showDashboard(true);
    await refresh();
  } catch (err) {
    toast(err.status === 401 ? t("admin.wrongPassword") : err.message, true);
  }
});

$("logoutBtn").addEventListener("click", async () => {
  try { await api("/admin/logout", { method: "POST", headers: asAdmin() }); } catch (e) { /* всё равно выходим */ }
  logout();
});

$("search").addEventListener("input", renderRows);
$("statusFilter").addEventListener("change", renderRows);

$("bookingRows").addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-act]");
  if (!btn) return;
  const { id, act } = btn.dataset;
  if (act === "cancel" && !window.confirm(cancelQuestion(state.bookings.find((b) => b.id === Number(id))))) return;
  btn.disabled = true;
  try {
    await adminApi(`/bookings/${id}/${act}`, { method: "POST" });
    toast(t("bookings.done"));
  } catch (err) {
    if (err.status !== 401) toast(err.message, true);
  }
  await refresh();
});

// ---------- Старт ----------
async function init() {
  setupHeader(renderAll);
  state.categories = await api("/rooms/categories");
  showDashboard(Boolean(state.token));
  await refresh();
  setInterval(refresh, 30000);
}

init().catch((err) => toast(err.message, true));
