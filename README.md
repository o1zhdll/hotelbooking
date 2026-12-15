# Hotel Booking API — проект по паттернам проектирования

REST API и веб-интерфейс системы бронирования отеля на **Python + FastAPI + SQLite**.


## Отель

60 номеров на 7 этажах. Гость выбирает **категорию, даты и тариф**, а конкретный номер система подбирает сама и сообщает **после оплаты**.

| Категория | Номера | Кол-во | Гостей | «Ночь» (20:00 → 10:00) | «Сутки» (12:00 → 12:00, ×2.2) |
|---|---|---|---|---|---|
| Comfort | 101–310 | 30 | до 2 | 20 000 ₸ | 44 000 ₸ |
| Superior | 401–509 | 19 | до 3 | 45 000 ₸ | 99 000 ₸ |
| Deluxe | 601–610 | 10 | до 3 | 80 000 ₸ | 176 000 ₸ |
| Presidential Suite | 701 | 1 | до 4 | 150 000 ₸ | 330 000 ₸ |

Номерной фонд задан в `app/domain/inventory.py` и создаётся автоматически при первом запуске.
На главной странице видно, сколько номеров занято и свободно сегодня, а на выбранные даты показано, сколько свободно в каждой категории.

В проекте реализовано **10 паттернов GoF** из всех трёх групп (по требованиям нужно минимум 6):

| Группа | Паттерн | Где в коде | Зачем |
|---|---|---|---|
| Порождающий | **Singleton** | `app/core/config.py` | Одна конфигурация на всё приложение |
| Порождающий | **Factory Method** | `app/domain/room_factory.py` | Создание номеров Comfort / Superior / Deluxe / Presidential Suite |
| Порождающий | **Builder** | `app/domain/booking_builder.py` | Пошаговая сборка брони с необязательными полями |
| Структурный | **Adapter** | `app/payments/adapters.py` | Kaspi и GlobalPay под единым интерфейсом оплаты |
| Структурный | **Decorator** | `app/pricing/extras.py` | Доп. услуги (завтрак, трансфер, парковка) поверх цены |
| Структурный | **Facade** | `app/services/booking_facade.py` | Простой вход для API, сложность спрятана внутри |
| Поведенческий | **Strategy** | `app/pricing/strategies.py` | Правила цены (`pricing/strategies.py`) и подбор номера гостю (`domain/allocation.py`) |
| Поведенческий | **State** | `app/domain/booking_states.py` | Жизненный цикл брони и допустимые переходы |
| Поведенческий | **Observer** | `app/events/` | Уведомления email/SMS и аудит по событиям |
| Поведенческий | **Chain of Responsibility** | `app/validation/chain.py` | Цепочка проверок новой брони |

Подробный разбор каждого паттерна (проблема, решение, альтернативы, связь с SOLID) лежит в [`docs/PATTERNS.md`](docs/PATTERNS.md).
UML-диаграммы — в [`docs/UML.md`](docs/UML.md).

## Запуск

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

- Веб-интерфейс: http://127.0.0.1:8000/ (в шапке переключатели темы и языка RU/EN, выбор запоминается)
- Swagger UI: http://127.0.0.1:8000/docs (своя страница: тот же дизайн и переключатель темы, Swagger раздаётся локально без CDN, примеры запросов рабочие)

## База данных

Данные хранятся в SQLite-файле `hotel.db`. Он создаётся сам при первом запуске, ничего ставить не нужно.
Другой путь задаётся переменной окружения `DATABASE_PATH`. Чтобы начать с чистой базы, удалите `hotel.db`.

**Защита от двойного бронирования** одного номера на пересекающиеся даты работает на трёх уровнях:

1. **Проверка в коде:** `AvailabilityValidator` в цепочке валидаторов (Chain of Responsibility).
2. **Атомарная транзакция** (`BEGIN IMMEDIATE`): проверка и запись выполняются как одна операция, поэтому одновременные запросы встают в очередь и не проскакивают.
3. **Триггеры в базе** `no_overlap_insert` и `no_overlap_update`: SQLite сама отклонит пересекающуюся бронь, даже если запись пришла в обход кода.

Отменённые и завершённые брони номер не занимают. Если выезд и следующий заезд приходятся на один день, это разрешено.
Тесты: `tests/test_database.py`. Там 10 параллельных запросов на один номер, и проходит ровно один; а при 12 запросах на 3 номера каждый из трёх гостей получает свой номер.

## Тесты и качество кода

```bash
pytest            # 64 теста: паттерны, API, база данных и гонка запросов
ruff check .      # линтер (PEP 8, импорты, bugbear, упрощения)
ruff format .     # автоформатирование
```

## Сценарий для демонстрации

**В веб-интерфейсе** (http://127.0.0.1:8000/):

1. Наверху виден счётчик «свободно N из 60» и разбивка по категориям.
2. Выберите даты и тариф «Ночь» или «Сутки»; цены в карточках пересчитаются (×2.2).
3. Выберите категорию, заполните данные гостя и отметьте доп. услуги; итог считается автоматически *(Strategy + Decorator)*.
4. «Забронировать»: бронь в статусе «ожидает оплаты», номер скрыт *(Builder + Chain of Responsibility + Strategy подбора номера)*.
5. «Оплатить Kaspi»: появляется «Ваш номер: 601» *(Adapter + State)*, а в уведомлениях email и SMS *(Observer)*.
6. «Заселить», затем «Выселить» *(State)*. Попробуйте забронировать Presidential Suite дважды на одни даты: второй раз мест не будет.

**Через Swagger** (`/docs`): `GET /rooms/categories` → `GET /occupancy` → `POST /bookings/quote` → `POST /bookings` → `POST /bookings/{id}/pay` → `check-in` / `check-out`.

Пример тела для `/bookings`:

```json
{
  "room_type": "deluxe",
  "stay_type": "day",
  "guest": {"full_name": "Olzhas Nurlanov", "email": "olzhas@example.com", "phone": "+77011234567"},
  "check_in": "2027-07-02",
  "check_out": "2027-07-04",
  "guests_count": 2,
  "extras": ["breakfast"]
}
```

По умолчанию цена считается ровно по прайсу (`pricing_strategy: "standard"`). Сезонные и выходные наценки (`seasonal`, `weekend`, `dynamic`) остались как пример паттерна Strategy, их можно передать в запросе.

## Архитектура

```
app/
├── core/          конфиг (Singleton), доменные исключения
├── domain/        сущности и номерной фонд: Room, Booking, StayType, inventory; Factory Method, Builder, State, подбор номера
├── pricing/       Strategy (цена проживания), Decorator (доп. услуги)
├── payments/      сторонние SDK + Adapter
├── events/        Observer: шина событий и подписчики
├── validation/    Chain of Responsibility
├── repositories/  хранилища: base (интерфейсы), sqlite (основное), memory (для тестов)
├── services/      Facade — бизнес-сценарии
├── api/           FastAPI: схемы, роуты, DI-контейнер
├── static/        веб-интерфейс и /docs (HTML/CSS/JS), общая тема в theme.css, swagger/ — локальная копия Swagger UI
└── main.py        точка входа
tests/             pytest
docs/              разбор паттернов, UML
```

Слои зависят только «внутрь»: `api → services → domain`. Домен ничего не знает про FastAPI.
Конкретные реализации связываются в одном месте — `app/api/container.py` (Dependency Injection).

## Распределение по команде (предложение)

| Участник | Модули | Паттерны |
|---|---|---|
| 1 | `domain/`, `validation/` | Factory Method, Builder, State, Chain of Responsibility |
| 2 | `pricing/`, `payments/` | Strategy, Decorator, Adapter |
| 3 | `events/`, `services/`, `api/`, `core/` | Observer, Facade, Singleton |

## Что дальше (roadmap)

- [x] Утвердить тему у преподавателя
- [x] SQLite с защитой от двойного бронирования
- [x] 60 номеров, 4 категории, тарифы «Ночь» и «Сутки», номер выдаётся после оплаты
- [ ] Ещё паттерны: Command (отмена/повтор операций), Proxy (кеширование), Template Method (отчёты), Memento (история брони)
- [ ] Раздел «рефакторинг: до/после» для отчёта
- [ ] Отчёт на 15–20 стр. и презентация на 7–10 мин
