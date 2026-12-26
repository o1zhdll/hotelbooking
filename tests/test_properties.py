"""
Property-based (fuzz) тесты на Hypothesis.

Вместо нескольких примеров вручную Hypothesis генерирует сотни случайных
сценариев (брони, оплаты, отмены, заселения в случайном порядке) и после
каждого шага проверяет инварианты системы. Если находит нарушение, сам
упрощает сценарий до минимального и показывает его.
"""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

from app.core.exceptions import DomainError, InvalidTransitionError, ValidationError
from app.domain.allocation import BestFitAllocation, FirstFreeAllocation
from app.domain.booking import Guest
from app.domain.booking_states import BookingStatus
from app.domain.room import ComfortRoom, RoomType
from app.domain.stay import StayType
from app.events.event_bus import EventBus
from app.pricing.extras import EXTRAS, StayPrice, apply_extras
from app.pricing.strategies import StandardPricing
from app.repositories.memory import InMemoryBookingRepository, InMemoryRoomRepository
from app.services.booking_facade import BookingDraft, BookingFacade

TODAY = date(2027, 1, 4)
GUEST = Guest(full_name="Fuzz Guest", email="fuzz@example.com", phone="+77011234567")
ACTIVE = {BookingStatus.PENDING, BookingStatus.CONFIRMED, BookingStatus.CHECKED_IN}

stay_dates = st.tuples(st.integers(0, 40), st.integers(1, 10)).map(
    lambda t: (TODAY + timedelta(days=t[0]), TODAY + timedelta(days=t[0] + t[1]))
)


def _overlap(a_in, a_out, b_in, b_out) -> bool:
    return a_in < b_out and b_in < a_out


# ---------- Модель отеля со случайными действиями ----------
class HotelMachine(RuleBasedStateMachine):
    """Маленький отель: 3 Comfort и 1 Presidential. Случайные действия гостей и персонала."""

    def __init__(self):
        super().__init__()
        self.now = datetime(2027, 1, 4, 9, 0, tzinfo=UTC)
        self.today = TODAY
        self.facade = BookingFacade(
            rooms=InMemoryRoomRepository(),
            bookings=InMemoryBookingRepository(),
            events=EventBus(),
            today=lambda: self.today,
            now=lambda: self.now,
        )
        for n in ("101", "102", "103"):
            self.facade.add_room(RoomType.COMFORT, n, Decimal("20000"))
        self.facade.add_room(RoomType.PRESIDENTIAL, "701", Decimal("150000"))
        self.ids: list[int] = []

    def _free_rooms_oracle(self, room_type, check_in, check_out) -> int:
        """Независимый «наивный» подсчёт свободных номеров — с ним сверяем систему."""
        rooms = [r for r in self.facade.list_rooms() if r.room_type is room_type]
        busy = {
            b.room_id
            for b in self.facade.list_bookings()
            if b.status in ACTIVE and _overlap(b.check_in, b.check_out, check_in, check_out)
        }
        return sum(1 for r in rooms if r.id not in busy)

    @rule(
        room_type=st.sampled_from([RoomType.COMFORT, RoomType.PRESIDENTIAL]),
        dates=stay_dates,
        stay_type=st.sampled_from(list(StayType)),
        guests=st.integers(1, 4),
    )
    def book(self, room_type, dates, stay_type, guests):
        check_in, check_out = dates
        check_in += self.today - TODAY  # даты брони считаем от текущего «сегодня»
        check_out += self.today - TODAY
        self.facade.list_bookings()  # применить истечение до подсчёта оракула
        free_before = self._free_rooms_oracle(room_type, check_in, check_out)
        night_too_long = stay_type is StayType.NIGHT and (check_out - check_in).days > 1
        capacity = 2 if room_type is RoomType.COMFORT else 4
        draft = BookingDraft(room_type, GUEST, check_in, check_out, stay_type=stay_type, guests_count=guests)
        try:
            booking = self.facade.create_booking(draft)
        except ValidationError:
            # Отказ допустим, только если мест нет, гостей слишком много или «Ночь» дольше одной ночи
            assert free_before == 0 or guests > capacity or night_too_long
            return
        assert free_before > 0 and guests <= capacity, "система продала номер, которого нет"
        assert not night_too_long, "«Ночь» продана на несколько ночей"
        assert booking.room_number is not None
        self.ids.append(booking.id)

    @rule(minutes=st.integers(0, 45))
    def time_passes(self, minutes):
        """Идут минуты: неоплаченные брони должны истекать."""
        self.now += timedelta(minutes=minutes)

    @rule(days=st.integers(0, 5))
    def days_pass(self, days):
        """Сдвигаем «сегодня», чтобы заселение по датам иногда было возможно."""
        self.today += timedelta(days=days)
        self.now += timedelta(days=days)

    @precondition(lambda self: self.ids)
    @rule(data=st.data(), action=st.sampled_from(["pay", "check_in", "check_out", "cancel"]))
    def act(self, data, action):
        booking_id = data.draw(st.sampled_from(self.ids))
        booking = self.facade.get_booking(booking_id)  # здесь же истекают просроченные
        before = booking.status
        try:
            if action == "pay":
                self.facade.pay(booking_id, data.draw(st.sampled_from(["kaspi", "globalpay"])))
            else:
                getattr(self.facade, action)(booking_id)
        except InvalidTransitionError:
            assert self.facade.get_booking(booking_id).status is before, "неудачный переход изменил статус"
            return
        except ValidationError:
            # Единственная причина отказа здесь — заселение вне дат брони
            assert action == "check_in" and before is BookingStatus.CONFIRMED
            assert not (booking.check_in <= self.today < booking.check_out)
            assert self.facade.get_booking(booking_id).status is before
            return
        if action == "check_in":
            assert booking.check_in <= self.today < booking.check_out, "заселили вне дат брони"
        after = self.facade.get_booking(booking_id).status
        allowed = {
            "pay": (BookingStatus.PENDING, BookingStatus.CONFIRMED),
            "check_in": (BookingStatus.CONFIRMED, BookingStatus.CHECKED_IN),
            "check_out": (BookingStatus.CHECKED_IN, BookingStatus.COMPLETED),
        }
        if action == "cancel":
            assert before in (BookingStatus.PENDING, BookingStatus.CONFIRMED)
            assert after is BookingStatus.CANCELLED
        else:
            assert (before, after) == allowed[action]

    @invariant()
    def no_room_double_booked(self):
        active = [b for b in self.facade.list_bookings() if b.status in ACTIVE]
        for i, a in enumerate(active):
            for b in active[i + 1 :]:
                if a.room_id == b.room_id:
                    assert not _overlap(a.check_in, a.check_out, b.check_in, b.check_out), (
                        f"номер {a.room_number} продан дважды: #{a.id} и #{b.id}"
                    )

    @invariant()
    def unpaid_bookings_expire(self):
        deadline = self.now - self.facade.payment_timeout
        for b in self.facade.list_bookings():  # list_bookings запускает истечение
            if b.status is BookingStatus.PENDING:
                assert b.created_at > deadline, f"бронь #{b.id} не оплачена 30+ минут, но не отменена"

    @invariant()
    def room_hidden_until_paid(self):
        for b in self.facade.list_bookings():
            assert b.room_revealed == (
                b.status in (BookingStatus.CONFIRMED, BookingStatus.CHECKED_IN, BookingStatus.COMPLETED)
            )

    @invariant()
    def paid_bookings_have_reference(self):
        for b in self.facade.list_bookings():
            if b.status in (BookingStatus.CONFIRMED, BookingStatus.CHECKED_IN, BookingStatus.COMPLETED):
                assert b.payment_reference
            if b.status is BookingStatus.PENDING:
                assert b.payment_reference is None

    @invariant()
    def occupancy_matches_oracle(self):
        for offset in (0, 5, 20):
            ci = TODAY + timedelta(days=offset)
            co = ci + timedelta(days=1)
            occ = self.facade.occupancy(ci, co)
            assert occ.free + occ.occupied == occ.total == 4
            for cat in occ.categories:
                assert cat.free == self._free_rooms_oracle(cat.room_type, ci, co)
                assert 0 <= cat.free <= cat.total


HotelMachine.TestCase.settings = settings(
    max_examples=300, stateful_step_count=40, deadline=None, suppress_health_check=[HealthCheck.too_slow]
)
TestHotelFuzz = HotelMachine.TestCase


# ---------- Цена ----------
@given(
    rate=st.integers(1, 1_000_000).map(Decimal),
    dates=stay_dates,
    stay_type=st.sampled_from(list(StayType)),
    guests=st.integers(1, 4),
    extras=st.lists(st.sampled_from(sorted(EXTRAS)), unique=True),
)
def test_standard_price_formula(rate, dates, stay_type, guests, extras):
    check_in, check_out = dates
    nights = (check_out - check_in).days
    stay = StandardPricing().calculate(rate * stay_type.multiplier(), check_in, check_out)
    total = apply_extras(StayPrice(stay, nights, "standard"), tuple(extras), nights, guests).total()

    expected_extras = sum(
        {
            "breakfast": Decimal(5000) * guests * nights,
            "airport_transfer": Decimal(12000),
            "late_checkout": Decimal(8000),
            "parking": Decimal(3000) * nights,
        }[e]
        for e in extras
    )
    assert stay == (rate * stay_type.multiplier() * nights).quantize(Decimal("1"))
    assert total == stay + expected_extras
    assert total > 0


# ---------- Подбор номера ----------
@given(
    taken=st.lists(st.tuples(st.integers(0, 4), stay_dates), max_size=12),
    request=stay_dates,
    strategy=st.sampled_from([FirstFreeAllocation(), BestFitAllocation()]),
)
def test_allocation_never_returns_busy_room(taken, request, strategy):
    rooms = [ComfortRoom(number=f"10{i}", base_rate=Decimal(1), id=i) for i in range(5)]
    by_room: dict = {}
    for room_idx, (ci, co) in taken:
        b = BookingDraft(RoomType.COMFORT, GUEST, ci, co)
        booking = BookingFacade._build(b)
        booking.assign_room(room_idx, f"10{room_idx}")
        by_room.setdefault(room_idx, []).append(booking)

    check_in, check_out = request
    chosen = strategy.choose(rooms, by_room, check_in, check_out)
    free = [
        r
        for r in rooms
        if not any(_overlap(b.check_in, b.check_out, check_in, check_out) for b in by_room.get(r.id, []))
    ]
    if not free:
        assert chosen is None
    else:
        assert chosen in free


# ---------- API не падает ни на каких входных данных ----------
json_values = st.recursive(
    st.none()
    | st.booleans()
    | st.integers()
    | st.floats(allow_nan=False, allow_infinity=False)
    | st.text(max_size=30),
    lambda children: (
        st.lists(children, max_size=3) | st.dictionaries(st.text(max_size=10), children, max_size=3)
    ),
    max_leaves=10,
)


@settings(max_examples=300, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
    body=st.fixed_dictionaries(
        {},
        optional={
            "room_type": st.sampled_from(["comfort", "presidential", "", "x"]) | json_values,
            "stay_type": st.sampled_from(["night", "day"]) | json_values,
            "guest": st.fixed_dictionaries(
                {
                    "full_name": st.text(max_size=40),
                    "email": st.sampled_from(["a@b.kz", "bad", ""]) | st.text(max_size=20),
                    "phone": st.sampled_from(["+77011234567", "123"]) | st.text(max_size=20),
                }
            )
            | json_values,
            "check_in": st.dates(date(2026, 1, 1), date(2030, 1, 1)).map(str) | json_values,
            "check_out": st.dates(date(2026, 1, 1), date(2030, 1, 1)).map(str) | json_values,
            "guests_count": st.integers(-5, 1000) | json_values,
            "extras": st.lists(st.sampled_from([*sorted(EXTRAS), "spa", ""]), max_size=6) | json_values,
            "pricing_strategy": st.sampled_from(["standard", "dynamic", "vip"]) | json_values,
        },
    ),
    endpoint=st.sampled_from(["/bookings", "/bookings/quote"]),
)
def test_api_never_returns_500(client, body, endpoint):
    response = client.post(endpoint, json=body)
    assert response.status_code in (201, 200, 404, 409, 422, 429), response.text


@settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
    check_in=st.one_of(st.none(), st.dates(date(1, 1, 1), date(9999, 12, 31)).map(str), st.text(max_size=12)),
    check_out=st.one_of(
        st.none(), st.dates(date(1, 1, 1), date(9999, 12, 31)).map(str), st.text(max_size=12)
    ),
)
def test_occupancy_never_returns_500(client, check_in, check_out):
    params = {k: v for k, v in (("check_in", check_in), ("check_out", check_out)) if v is not None}
    assert client.get("/occupancy", params=params).status_code in (200, 422)


def test_domain_errors_are_domain_errors():
    """Все ошибки бизнес-логики наследуются от DomainError, иначе API ответит 500."""
    for exc in (ValidationError, InvalidTransitionError):
        assert issubclass(exc, DomainError)
