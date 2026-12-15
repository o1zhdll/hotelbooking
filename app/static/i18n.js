// Переводы интерфейса. Чтобы добавить язык, добавьте объект с теми же ключами.
const I18N = {
  ru: {
    "theme.light": "Светлая",
    "theme.dark": "Тёмная",
    "theme.toggle": "Переключить тему",

    "occ.today": "Сегодня, {date}",
    "occ.freeOf": "из {total} номеров свободно",
    "occ.busy": "Занято",
    "occ.free": "Свободно",
    "occ.cat": "{free} из {total} свободно",

    "booking.title": "Забронировать номер",
    "step.when": "Когда и на сколько",
    "step.category": "Категория номера",
    "step.guest": "Данные гостя",
    "booking.checkIn": "Заезд",
    "booking.checkOut": "Выезд",
    "booking.guests": "Гостей",
    "booking.name": "Имя и фамилия",
    "booking.phone": "Телефон",
    "booking.extras": "Дополнительные услуги",
    "booking.submit": "Забронировать",
    "booking.roomHint": "Номер комнаты мы сообщим сразу после оплаты.",
    "booking.created": "Бронь создана. Оплатите её, чтобы получить номер комнаты.",
    "booking.pickCategory": "Выберите категорию номера",
    "booking.total": "Итого за {n} {unit}",
    "booking.fillGuest": "Заполните имя, email и телефон",

    "stay.night": "Ночь",
    "stay.day": "Сутки",
    "unit.night": "ноч.",
    "unit.day": "сут.",
    "per.night": "за ночь",
    "per.day": "за сутки",

    "cat.comfort": "Уютный номер для одного или двоих: всё необходимое для отдыха.",
    "cat.superior": "Просторный номер с рабочей зоной и мини-баром.",
    "cat.deluxe": "Повышенный комфорт, ванна и вид на горы.",
    "cat.presidential": "Единственный люкс отеля: гостиная, джакузи, панорама и личный дворецкий.",
    "cat.upTo": "до {n} гостей",
    "cat.left": "Свободно: {n}",
    "cat.none": "Нет мест на эти даты",
    "cat.tooSmall": "Не подходит для {n} гостей",

    "extra.breakfast": "Завтрак",
    "extra.airport_transfer": "Трансфер из аэропорта",
    "extra.late_checkout": "Поздний выезд",
    "extra.parking": "Парковка",

    "bookings.title": "Мои брони",
    "bookings.empty": "Броней пока нет",
    "bookings.roomPending": "Номер будет назначен после оплаты",
    "bookings.room": "Ваш номер: {n}",
    "bookings.guests": "гост.",
    "bookings.payKaspi": "Оплатить Kaspi",
    "bookings.payGlobal": "Оплатить картой",
    "bookings.checkIn": "Заселить",
    "bookings.checkOut": "Выселить",
    "bookings.cancel": "Отменить",
    "bookings.done": "Готово",
    "bookings.paid": "Оплачено! Ваш номер: {n}",

    "status.pending": "ожидает оплаты",
    "status.confirmed": "подтверждена",
    "status.checked_in": "заселён",
    "status.completed": "завершена",
    "status.cancelled": "отменена",

    "notifications.title": "Уведомления",
    "notifications.empty": "Пока пусто",
    "event.booking.created": "Бронь #{id} создана и ожидает оплаты.",
    "event.booking.confirmed": "Оплата получена. Бронь #{id} подтверждена. Ваш номер: {room}.",
    "event.booking.cancelled": "Бронь #{id} отменена.",
    "event.guest.checked_in": "Добро пожаловать! Вы заселены (бронь #{id}, номер {room}).",
    "event.guest.checked_out": "Спасибо, что выбрали нас! (бронь #{id})",
  },

  en: {
    "theme.light": "Light",
    "theme.dark": "Dark",
    "theme.toggle": "Toggle theme",

    "occ.today": "Today, {date}",
    "occ.freeOf": "of {total} rooms available",
    "occ.busy": "Occupied",
    "occ.free": "Available",
    "occ.cat": "{free} of {total} available",

    "booking.title": "Book a room",
    "step.when": "Dates and stay type",
    "step.category": "Room category",
    "step.guest": "Guest details",
    "booking.checkIn": "Check-in",
    "booking.checkOut": "Check-out",
    "booking.guests": "Guests",
    "booking.name": "Full name",
    "booking.phone": "Phone",
    "booking.extras": "Extras",
    "booking.submit": "Book now",
    "booking.roomHint": "Your room number will be shown right after payment.",
    "booking.created": "Booking created. Pay to receive your room number.",
    "booking.pickCategory": "Choose a room category",
    "booking.total": "Total for {n} {unit}",
    "booking.fillGuest": "Fill in name, email and phone",

    "stay.night": "Night",
    "stay.day": "Full day",
    "unit.night": "night(s)",
    "unit.day": "day(s)",
    "per.night": "per night",
    "per.day": "per day",

    "cat.comfort": "A cosy room for one or two with everything you need.",
    "cat.superior": "A spacious room with a work area and minibar.",
    "cat.deluxe": "Extra comfort, a bathtub and mountain views.",
    "cat.presidential": "Our only suite: living room, jacuzzi, panoramic view and a personal butler.",
    "cat.upTo": "up to {n} guests",
    "cat.left": "Available: {n}",
    "cat.none": "Fully booked for these dates",
    "cat.tooSmall": "Not for {n} guests",

    "extra.breakfast": "Breakfast",
    "extra.airport_transfer": "Airport transfer",
    "extra.late_checkout": "Late checkout",
    "extra.parking": "Parking",

    "bookings.title": "My bookings",
    "bookings.empty": "No bookings yet",
    "bookings.roomPending": "Room number assigned after payment",
    "bookings.room": "Your room: {n}",
    "bookings.guests": "guest(s)",
    "bookings.payKaspi": "Pay with Kaspi",
    "bookings.payGlobal": "Pay by card",
    "bookings.checkIn": "Check in",
    "bookings.checkOut": "Check out",
    "bookings.cancel": "Cancel",
    "bookings.done": "Done",
    "bookings.paid": "Paid! Your room: {n}",

    "status.pending": "awaiting payment",
    "status.confirmed": "confirmed",
    "status.checked_in": "checked in",
    "status.completed": "completed",
    "status.cancelled": "cancelled",

    "notifications.title": "Notifications",
    "notifications.empty": "Nothing yet",
    "event.booking.created": "Booking #{id} is created and awaits payment.",
    "event.booking.confirmed": "Payment received. Booking #{id} is confirmed. Your room: {room}.",
    "event.booking.cancelled": "Booking #{id} has been cancelled.",
    "event.guest.checked_in": "Welcome! You are checked in (booking #{id}, room {room}).",
    "event.guest.checked_out": "Thank you for staying with us (booking #{id}).",
  },
};

function currentLang() {
  return document.documentElement.lang === "en" ? "en" : "ru";
}

// t("cat.upTo", { n: 3 }) → «до 3 гостей»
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
