// Переводы интерфейса. Чтобы добавить язык, добавьте объект с теми же ключами.
const I18N = {
  ru: {
    "theme.light": "Светлая",
    "theme.dark": "Тёмная",
    "theme.toggle": "Переключить тему",

    "rooms.title": "Номера",
    "rooms.type.standard": "Standard (2 гостя)",
    "rooms.type.deluxe": "Deluxe (3 гостя)",
    "rooms.type.suite": "Suite (4 гостя)",
    "rooms.number": "Номер, напр. 101",
    "rooms.rate": "Цена/ночь, ₸",
    "rooms.add": "Добавить",
    "rooms.seed": "Добавить демо-номера",
    "rooms.empty": "Номеров пока нет",
    "rooms.upTo": "до {n} гостей",
    "rooms.perNight": "/ночь",
    "rooms.option": "№{number} — {type}, до {n} гостей",
    "rooms.added": "Номер добавлен",
    "rooms.seeded": "Добавлено номеров: {n}",
    "rooms.alreadySeeded": "Демо-номера уже добавлены",

    "booking.title": "Новая бронь",
    "booking.room": "Номер",
    "booking.checkIn": "Заезд",
    "booking.checkOut": "Выезд",
    "booking.guests": "Гостей",
    "booking.name": "Имя гостя",
    "booking.phone": "Телефон",
    "booking.tariff": "Тариф",
    "booking.extras": "Доп. услуги",
    "booking.quote": "Рассчитать цену",
    "booking.submit": "Забронировать",
    "booking.total": "Итого",
    "booking.created": "Бронь создана",

    "tariff.dynamic": "Динамический (сезон + выходные + скидка)",
    "tariff.standard": "Стандартный",
    "tariff.weekend": "Выходные дороже",
    "tariff.seasonal": "Сезонный",
    "tariff.long_stay": "Скидка за долгое проживание",

    "extra.breakfast": "Завтрак",
    "extra.airport_transfer": "Трансфер из аэропорта",
    "extra.late_checkout": "Поздний выезд",
    "extra.parking": "Парковка",

    "bookings.title": "Брони",
    "bookings.empty": "Броней пока нет",
    "bookings.room": "номер",
    "bookings.nights": "ноч.",
    "bookings.guests": "гост.",
    "bookings.payKaspi": "Оплатить Kaspi",
    "bookings.payGlobal": "Оплатить GlobalPay",
    "bookings.checkIn": "Заселить",
    "bookings.checkOut": "Выселить",
    "bookings.cancel": "Отменить",
    "bookings.done": "Готово",

    "status.pending": "ожидает оплаты",
    "status.confirmed": "подтверждена",
    "status.checked_in": "заселён",
    "status.completed": "завершена",
    "status.cancelled": "отменена",

    "notifications.title": "Уведомления",
    "notifications.empty": "Пока пусто",
  },

  en: {
    "theme.light": "Light",
    "theme.dark": "Dark",
    "theme.toggle": "Toggle theme",

    "rooms.title": "Rooms",
    "rooms.type.standard": "Standard (2 guests)",
    "rooms.type.deluxe": "Deluxe (3 guests)",
    "rooms.type.suite": "Suite (4 guests)",
    "rooms.number": "Room no., e.g. 101",
    "rooms.rate": "Rate/night, ₸",
    "rooms.add": "Add",
    "rooms.seed": "Add demo rooms",
    "rooms.empty": "No rooms yet",
    "rooms.upTo": "up to {n} guests",
    "rooms.perNight": "/night",
    "rooms.option": "#{number} — {type}, up to {n} guests",
    "rooms.added": "Room added",
    "rooms.seeded": "Rooms added: {n}",
    "rooms.alreadySeeded": "Demo rooms already added",

    "booking.title": "New booking",
    "booking.room": "Room",
    "booking.checkIn": "Check-in",
    "booking.checkOut": "Check-out",
    "booking.guests": "Guests",
    "booking.name": "Guest name",
    "booking.phone": "Phone",
    "booking.tariff": "Rate plan",
    "booking.extras": "Extras",
    "booking.quote": "Get price",
    "booking.submit": "Book now",
    "booking.total": "Total",
    "booking.created": "Booking created",

    "tariff.dynamic": "Dynamic (season + weekend + discount)",
    "tariff.standard": "Standard",
    "tariff.weekend": "Weekend markup",
    "tariff.seasonal": "Seasonal",
    "tariff.long_stay": "Long stay discount",

    "extra.breakfast": "Breakfast",
    "extra.airport_transfer": "Airport transfer",
    "extra.late_checkout": "Late checkout",
    "extra.parking": "Parking",

    "bookings.title": "Bookings",
    "bookings.empty": "No bookings yet",
    "bookings.room": "room",
    "bookings.nights": "night(s)",
    "bookings.guests": "guest(s)",
    "bookings.payKaspi": "Pay with Kaspi",
    "bookings.payGlobal": "Pay with GlobalPay",
    "bookings.checkIn": "Check in",
    "bookings.checkOut": "Check out",
    "bookings.cancel": "Cancel",
    "bookings.done": "Done",

    "status.pending": "awaiting payment",
    "status.confirmed": "confirmed",
    "status.checked_in": "checked in",
    "status.completed": "completed",
    "status.cancelled": "cancelled",

    "notifications.title": "Notifications",
    "notifications.empty": "Nothing yet",
  },
};

function currentLang() {
  return document.documentElement.lang === "en" ? "en" : "ru";
}

// t("rooms.upTo", { n: 3 }) → «до 3 гостей»
function t(key, params = {}) {
  const text = I18N[currentLang()][key] ?? I18N.ru[key] ?? key;
  return text.replace(/\{(\w+)\}/g, (_, name) => params[name] ?? "");
}

// Переводит статичную разметку по атрибутам data-i18n*
function translateStatic() {
  document.querySelectorAll("[data-i18n]").forEach((el) => (el.textContent = t(el.dataset.i18n)));
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => (el.placeholder = t(el.dataset.i18nPlaceholder)));
  document.querySelectorAll("[data-i18n-aria]").forEach((el) => el.setAttribute("aria-label", t(el.dataset.i18nAria)));
  document.querySelectorAll("[data-lang]").forEach((btn) => btn.classList.toggle("active", btn.dataset.lang === currentLang()));
}
