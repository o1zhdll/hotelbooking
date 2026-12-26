// Страница гостя: занятость, бронирование, «Мои брони».
// Брони гостя хранятся на этом устройстве как пары {id, code}; код — единственный ключ к брони.

const MY_BOOKINGS_KEY = "myBookings";

const state = {
  options: null,
  categories: [],
  today: null, // занятость на сегодня
  forDates: null, // занятость на выбранные даты
  mine: store.get(MY_BOOKINGS_KEY, []), // [{id, code}]
  bookings: [], // загруженные брони гостя
  notifications: [],
  selected: null, // выбранная категория
  quote: null,
  quoteError: null,
  created: null, // только что созданная бронь (с кодом)
};

const saveMine = () => store.set(MY_BOOKINGS_KEY, state.mine);
const codeFor = (id) => state.mine.find((m) => m.id === id)?.code;
const asGuest = (id) => ({ "X-Booking-Code": codeFor(id) });

// ---------- Форма ----------
const form = $("bookingForm");
const formValue = (name) => form.elements[name].value;
const stayType = () => form.querySelector("input[name=stay_type]:checked").value;
const guestsCount = () => Math.max(1, Number(formValue("guests_count")) || 1);
const PRICE_FIELDS = new Set(["check_in", "check_out", "guests_count", "stay_type", "extras"]);

const nightsCount = () =>
  Math.round((new Date(formValue("check_out")) - new Date(formValue("check_in"))) / 86400000);

// «Ночь» — только на одну ночь: для нескольких ночей переключаем на «Сутки», для одной возвращаем выбор
let switchedToDay = false;
function syncStayType() {
  const night = form.querySelector("input[name=stay_type][value=night]");
  const day = form.querySelector("input[name=stay_type][value=day]");
  night.disabled = nightsCount() > 1;
  if (night.disabled && night.checked) {
    day.checked = true;
    switchedToDay = true;
  } else if (!night.disabled && switchedToDay) {
    night.checked = true;
    switchedToDay = false;
  }
}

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
function renderCategories() {
  const free = Object.fromEntries((state.forDates?.categories || []).map((c) => [c.type, c.free]));
  const isDay = stayType() === "day";
  const guests = guestsCount();
  $("categories").innerHTML = state.categories
    .map((c) => {
      const left = free[c.type];
      const tooSmall = guests > c.capacity;
      const soldOut = left === 0;
      const status = tooSmall
        ? `<span class="tag muted">${t("cat.tooSmall", { n: guests })}</span>`
        : soldOut
          ? `<span class="tag danger">${t("cat.none")}</span>`
          : left !== undefined
            ? `<span class="tag ok">${t("cat.left", { n: left })}</span>`
            : "";
      return `<button type="button" class="category ${state.selected === c.type ? "selected" : ""}"
                data-type="${escapeHtml(c.type)}" aria-pressed="${state.selected === c.type}"
                ${tooSmall || soldOut ? "disabled" : ""}>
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
    .map((x) => `<label><input type="checkbox" name="extras" value="${escapeHtml(x)}" ${checked.has(x) ? "checked" : ""}> ${t("extra." + x)}</label>`)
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
  const nights = nightsCount();
  const unit = t(stayType() === "day" ? "unit.day" : "unit.night");
  box.innerHTML = `<div class="muted">${t("booking.total", { n: nights, unit })}</div>
    <div class="total">${money(state.quote.total)}</div>`;
  btn.disabled = !guestFilled();
  if (!guestFilled()) box.innerHTML += `<div class="muted small">${t("booking.fillGuest")}</div>`;
}

function renderCreated() {
  const card = $("createdCard");
  const b = state.created;
  if (!b) {
    card.classList.add("hidden");
    return;
  }
  card.classList.remove("hidden");
  card.innerHTML = `
    <h2>✅ ${t("created.title", { id: b.id })}</h2>
    <p>${t("created.codeIntro")}</p>
    <div class="code-box">
      <code id="createdCode">${escapeHtml(b.access_code)}</code>
      <button type="button" class="ghost small" id="copyCode">${t("created.copy")}</button>
    </div>
    <p class="muted small">${t("created.codeHint")}</p>
    <p class="warn-text">⏱ ${t("created.payBy", { time: prettyTime(b.payment_deadline) })}</p>
    <button type="button" class="ghost small" id="closeCreated">${t("created.close")}</button>`;
}

function minutesLeft(deadline) {
  return Math.max(0, Math.ceil((new Date(deadline) - Date.now()) / 60000));
}

function bookingActions(b) {
  const buttons =
    b.status === "pending"
      ? [["pay-kaspi", "bookings.payKaspi", "primary"], ["pay-globalpay", "bookings.payGlobal"], ["cancel", "bookings.cancel", "danger"]]
      : b.status === "confirmed"
        ? [["cancel", "bookings.cancel", "danger"]]
        : [];
  const finished = ["completed", "cancelled", "expired"].includes(b.status);
  if (finished) buttons.push(["forget", "bookings.forget", "ghost"]);
  return buttons
    .map(([act, key, cls]) => `<button class="small ${cls || "ghost"}" data-id="${b.id}" data-act="${act}">${t(key)}</button>`)
    .join("");
}

function roomLine(b) {
  if (b.room_number) return `<div class="room-line has-room">🔑 ${t("bookings.room", { n: escapeHtml(b.room_number) })}</div>`;
  if (b.status === "pending" && b.payment_deadline) {
    return `<div class="room-line warn">⏳ ${t("bookings.payWithin", { min: minutesLeft(b.payment_deadline), time: prettyTime(b.payment_deadline) })}</div>`;
  }
  if (b.status === "expired") return `<div class="room-line">${t("bookings.expiredHint")}</div>`;
  if (b.status === "cancelled") {
    if (b.refund_reference) return `<div class="room-line">💸 ${t("bookings.refunded", { sum: money(b.total_price) })}</div>`;
    return b.payment_reference ? `<div class="room-line">${t("bookings.notRefunded")}</div>` : "";
  }
  return `<div class="room-line">${t("bookings.roomPending")}</div>`;
}

function renderBookings() {
  const titles = Object.fromEntries(state.categories.map((c) => [c.type, c.title]));
  const list = state.bookings.slice().sort((a, b) => b.id - a.id);
  $("bookings").innerHTML = list.length
    ? list
        .map(
          (b) => `<div class="item booking">
            <div class="booking-main">
              <div class="booking-title">
                <strong>${escapeHtml(titles[b.room_type] || b.room_type)}</strong>
                <span class="muted">· ${t(b.stay_type === "day" ? "stay.day" : "stay.night")} · #${b.id}</span>
                ${statusBadge(b.status)}
              </div>
              <div class="meta">${prettyDate(b.check_in)}, ${b.check_in_time} → ${prettyDate(b.check_out)}, ${b.check_out_time}
                · ${b.guests_count} ${t("bookings.guests")} · <b>${money(b.total_price)}</b></div>
              ${roomLine(b)}
            </div>
            <div class="actions">${bookingActions(b)}</div>
          </div>`
        )
        .join("")
    : `<div class="empty">${t("bookings.empty")}</div>`;
}

function renderAll() {
  renderOccupancy(state.today);
  renderCategories();
  renderExtras();
  renderSummary();
  renderCreated();
  renderBookings();
  renderNotificationList($("notifications"), state.notifications, { showRecipient: false });
}

// ---------- Загрузка данных ----------
async function loadAvailability() {
  const ci = formValue("check_in");
  const co = formValue("check_out");
  const forDates = ci && co && co > ci ? await api(`/occupancy?check_in=${ci}&check_out=${co}`).catch(() => null) : null;
  if (ci !== formValue("check_in") || co !== formValue("check_out")) return; // даты уже сменили, ответ устарел
  state.forDates = forDates;
  const free = state.forDates?.categories.find((c) => c.type === state.selected)?.free;
  const cat = state.categories.find((c) => c.type === state.selected);
  if (free === 0 || (cat && guestsCount() > cat.capacity)) {
    state.selected = null;
    renderSummary(); // иначе кнопка «Забронировать» останется активной без категории
  }
  renderCategories();
}

async function loadMyBookings() {
  const results = await Promise.all(
    state.mine.map(async ({ id }) => {
      try {
        const [booking, notes] = await Promise.all([
          api(`/bookings/${id}`, { headers: asGuest(id) }),
          api(`/bookings/${id}/notifications`, { headers: asGuest(id) }),
        ]);
        return { booking, notes };
      } catch (err) {
        // 404: бронь удалена из базы или код больше не подходит — убираем её с устройства
        return err.status === 404 ? { gone: id } : null;
      }
    })
  );
  const gone = results.filter((r) => r?.gone).map((r) => r.gone);
  if (gone.length) {
    state.mine = state.mine.filter((m) => !gone.includes(m.id));
    saveMine();
  }
  const ok = results.filter((r) => r?.booking);
  state.bookings = ok.map((r) => r.booking);
  state.notifications = ok.flatMap((r) => r.notes).sort((a, b) => a.booking_id - b.booking_id);
}

let quoteTimer;
let quoteSeq = 0; // номер последнего расчёта: ответы на старые запросы отбрасываем
function updateQuote() {
  clearTimeout(quoteTimer);
  const seq = ++quoteSeq;
  state.quote = null;
  state.quoteError = null;
  renderSummary();
  if (!state.selected) return;
  quoteTimer = setTimeout(async () => {
    const body = payload();
    // для расчёта цены данные гостя не важны, подставляем заглушку, если поля ещё пустые
    if (!guestFilled()) body.guest = { full_name: "Guest", email: "guest@example.com", phone: "+77000000000" };
    let quote = null;
    let error = null;
    try {
      quote = await api("/bookings/quote", { method: "POST", body });
    } catch (err) {
      error = err.message;
    }
    if (seq !== quoteSeq) return; // пока ждали ответ, гость изменил даты или категорию
    state.quote = quote;
    state.quoteError = error;
    renderSummary();
  }, 250);
}

async function refresh() {
  const [today] = await Promise.all([api("/occupancy"), loadMyBookings()]);
  state.today = today;
  renderOccupancy(state.today);
  renderBookings();
  renderNotificationList($("notifications"), state.notifications, { showRecipient: false });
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

form.addEventListener("change", async (e) => {
  if (["check_in", "check_out", "guests_count"].includes(e.target.name)) {
    if (e.target.name === "check_in" && formValue("check_out") <= formValue("check_in")) {
      const next = new Date(formValue("check_in") + "T00:00:00");
      next.setDate(next.getDate() + 1);
      form.elements.check_out.value = isoDate(next);
    }
    syncStayType();
    await loadAvailability();
  }
  if (e.target.name === "stay_type") {
    switchedToDay = false; // гость выбрал тариф сам
    renderCategories();
  }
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
    const booking = await api("/bookings", { method: "POST", body: payload() });
    state.mine.push({ id: booking.id, code: booking.access_code });
    saveMine();
    state.created = booking;
    state.selected = null;
    state.quote = null;
    renderCreated();
    await refresh();
    renderSummary();
    $("createdCard").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (err) {
    toast(err.status === 429 ? t("booking.unpaidLimit") : err.message, true);
    await refresh();
    renderSummary(); // вернуть кнопку в рабочее состояние
  }
});

$("createdCard").addEventListener("click", async (e) => {
  if (e.target.id === "closeCreated") {
    state.created = null;
    renderCreated();
  }
  if (e.target.id === "copyCode") {
    try {
      await navigator.clipboard.writeText(state.created.access_code);
      toast(t("created.copied"));
    } catch (err) {
      // буфер обмена недоступен — выделяем код, чтобы его можно было скопировать вручную
      window.getSelection().selectAllChildren($("createdCode"));
    }
  }
});

$("bookings").addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-act]");
  if (!btn) return;
  const id = Number(btn.dataset.id);
  const act = btn.dataset.act;
  if (act === "forget") {
    state.mine = state.mine.filter((m) => m.id !== id);
    saveMine();
    await refresh();
    return;
  }
  if (act === "cancel" && !window.confirm(cancelQuestion(state.bookings.find((b) => b.id === id)))) return;
  btn.disabled = true;
  const headers = asGuest(id);
  try {
    if (act.startsWith("pay-")) {
      const booking = await api(`/bookings/${id}/pay`, { method: "POST", body: { provider: act.slice(4) }, headers });
      toast(t("bookings.paid", { n: booking.room_number }));
      if (state.created?.id === id) state.created = null;
      renderCreated();
    } else {
      const booking = await api(`/bookings/${id}/cancel`, { method: "POST", headers });
      toast(booking.refund_reference ? t("bookings.refunded", { sum: money(booking.total_price) }) : t("bookings.cancelled"));
    }
  } catch (err) {
    toast(err.message, true);
  }
  await refresh();
});

$("findForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = Number(e.target.elements.id.value);
  const code = e.target.elements.code.value.trim();
  // Кириллицу (А, В, С вместо латинских) нельзя передать в заголовке: fetch упал бы с «Нет связи с сервером»
  if (!/^[\x20-\x7e]+$/.test(code)) {
    toast(t("find.notFound"), true);
    return;
  }
  try {
    await api(`/bookings/${id}`, { headers: { "X-Booking-Code": code } });
    state.mine = state.mine.filter((m) => m.id !== id).concat({ id, code });
    saveMine();
    e.target.reset();
    toast(t("find.found", { id }));
    await refresh();
  } catch (err) {
    toast(err.status === 404 ? t("find.notFound") : err.message, true);
  }
});

// ---------- Старт ----------
async function init() {
  setupHeader(renderAll);

  const today = new Date();
  const after = new Date();
  after.setDate(after.getDate() + 1);
  const maxDay = new Date();
  maxDay.setMonth(maxDay.getMonth() + 6);
  form.elements.check_in.value = isoDate(today);
  form.elements.check_out.value = isoDate(after);
  form.elements.check_in.min = isoDate(today);
  form.elements.check_in.max = isoDate(maxDay);
  form.elements.check_out.min = isoDate(today);

  [state.options, state.categories] = await Promise.all([api("/options"), api("/rooms/categories")]);
  renderExtras();
  await refresh();
  renderSummary();

  // Таймер оплаты и автоотмена: раз в 30 секунд обновляем брони гостя
  setInterval(async () => {
    if (state.bookings.some((b) => b.status === "pending")) await refresh();
  }, 30000);
}

init().catch((err) => toast(err.message, true));
