"""Модульные тесты: по одному-два на каждый паттерн."""

from datetime import date
from decimal import Decimal

import pytest

from app.core.config import Settings
from app.core.exceptions import InvalidTransitionError, ValidationError
from app.domain.allocation import BestFitAllocation, FirstFreeAllocation
from app.domain.booking_builder import BookingBuilder
from app.domain.booking_states import BookingStatus
from app.domain.room import ComfortRoom, DeluxeRoom, PresidentialSuite, RoomType, SuperiorRoom
from app.domain.room_factory import get_room_creator
from app.domain.stay import StayType
from app.events.event_bus import DomainEvent, EventBus, EventListener, EventType
from app.payments.adapters import GlobalPayAdapter, KaspiPayAdapter
from app.payments.gateway import PaymentRequest
from app.pricing.extras import StayPrice, apply_extras
from app.pricing.strategies import (
    DynamicPricing,
    LongStayPricing,
    SeasonalPricing,
    StandardPricing,
    WeekendPricing,
)
from app.repositories.memory import InMemoryBookingRepository
from app.validation.chain import BookingRequestContext, build_validation_chain

RATE = Decimal("20000")


# ---------- Singleton ----------
def test_settings_is_singleton():
    assert Settings() is Settings()


# ---------- Factory Method ----------
@pytest.mark.parametrize(
    "room_type, cls, capacity",
    [
        (RoomType.COMFORT, ComfortRoom, 2),
        (RoomType.SUPERIOR, SuperiorRoom, 3),
        (RoomType.DELUXE, DeluxeRoom, 3),
        (RoomType.PRESIDENTIAL, PresidentialSuite, 4),
    ],
)
def test_factory_method_creates_right_room(room_type, cls, capacity):
    room = get_room_creator(room_type).register(" 101a ", RATE)
    assert isinstance(room, cls)
    assert room.capacity == capacity
    assert room.number == "101A"


def test_factory_rejects_non_positive_rate():
    with pytest.raises(ValueError):
        get_room_creator(RoomType.COMFORT).register("1", Decimal("0"))


# ---------- Builder ----------
def test_builder_builds_booking(guest):
    booking = (
        BookingBuilder()
        .in_category(RoomType.DELUXE)
        .with_stay_type(StayType.DAY)
        .for_guest(guest)
        .stay(date(2027, 1, 10), date(2027, 1, 12))
        .with_guests(2)
        .add_extra("breakfast")
        .add_extra("breakfast")
        .build()
    )
    assert booking.nights == 2
    assert booking.stay_type is StayType.DAY
    assert booking.room_id is None  # номер подбирает система, а не билдер
    assert booking.extras == ("breakfast",)
    assert booking.status is BookingStatus.PENDING


def test_builder_requires_mandatory_fields():
    with pytest.raises(ValueError, match="category, guest"):
        BookingBuilder().stay(date(2027, 1, 1), date(2027, 1, 2)).build()


# ---------- Strategy ----------
def test_standard_pricing():
    assert StandardPricing().calculate(RATE, date(2027, 1, 10), date(2027, 1, 13)) == Decimal("60000")


def test_weekend_pricing_marks_up_fri_and_sat():
    # 8 янв 2027 — пятница, 9 — суббота
    assert WeekendPricing().calculate(RATE, date(2027, 1, 8), date(2027, 1, 10)) == Decimal("48000")


def test_seasonal_pricing_in_july():
    assert SeasonalPricing().calculate(RATE, date(2027, 7, 5), date(2027, 7, 6)) == Decimal("26000")


def test_long_stay_discount():
    assert LongStayPricing().calculate(RATE, date(2027, 1, 10), date(2027, 1, 17)) == Decimal("126000")


def test_dynamic_combines_rules():
    # 1 ночь в высокий сезон и в пятницу: 20000 * 1.3 * 1.2
    assert DynamicPricing().calculate(RATE, date(2027, 7, 2), date(2027, 7, 3)) == Decimal("31200")


# ---------- Decorator ----------
def test_decorators_stack_extras():
    base = StayPrice(Decimal("60000"), nights=3, strategy_name="standard")
    price = apply_extras(base, ("breakfast", "airport_transfer", "parking"), nights=3, guests=2)
    # 60000 + 5000*2*3 + 12000 + 3000*3
    assert price.total() == Decimal("111000")
    assert len(price.breakdown()) == 4


def test_unknown_extra_rejected():
    with pytest.raises(ValueError):
        apply_extras(StayPrice(Decimal("1"), 1, "x"), ("spa",), 1, 1)


# ---------- Adapter ----------
def _request(amount="15000"):
    return PaymentRequest(1, Decimal(amount), "KZT", "a@b.kz", "+77011234567")


@pytest.mark.parametrize("adapter_cls, prefix", [(KaspiPayAdapter, "KASPI-"), (GlobalPayAdapter, "gp_")])
def test_adapters_unify_providers(adapter_cls, prefix):
    result = adapter_cls().pay(_request())
    assert result.success
    assert result.reference.startswith(prefix)


@pytest.mark.parametrize("adapter_cls", [KaspiPayAdapter, GlobalPayAdapter])
def test_adapters_translate_failures(adapter_cls):
    result = adapter_cls().pay(_request("0"))
    assert not result.success
    assert result.error


# ---------- Observer ----------
class _Spy(EventListener):
    def __init__(self):
        self.received = []

    def handle(self, event):
        self.received.append(event.type)


def test_event_bus_notifies_only_subscribers():
    bus, created_spy, all_spy = EventBus(), _Spy(), _Spy()
    bus.subscribe(EventType.BOOKING_CREATED, created_spy)
    bus.subscribe_all(all_spy)

    bus.publish(DomainEvent(EventType.BOOKING_CREATED, 1, {}))
    bus.publish(DomainEvent(EventType.BOOKING_CANCELLED, 1, {}))

    assert created_spy.received == [EventType.BOOKING_CREATED]
    assert all_spy.received == [EventType.BOOKING_CREATED, EventType.BOOKING_CANCELLED]


def test_unsubscribe():
    bus, spy = EventBus(), _Spy()
    bus.subscribe(EventType.BOOKING_CREATED, spy)
    bus.unsubscribe(EventType.BOOKING_CREATED, spy)
    bus.publish(DomainEvent(EventType.BOOKING_CREATED, 1, {}))
    assert spy.received == []


# ---------- State ----------
def _booking(guest):
    return (
        BookingBuilder()
        .in_category(RoomType.COMFORT)
        .for_guest(guest)
        .stay(date(2027, 1, 10), date(2027, 1, 12))
        .build()
    )


def test_full_lifecycle(guest):
    b = _booking(guest)
    b.confirm()
    b.start_stay()
    b.finish_stay()
    assert b.status is BookingStatus.COMPLETED
    assert not b.blocks_room


@pytest.mark.parametrize("action", ["start_stay", "finish_stay"])
def test_pending_cannot_skip_steps(guest, action):
    with pytest.raises(InvalidTransitionError):
        getattr(_booking(guest), action)()


def test_cancelled_is_final(guest):
    b = _booking(guest)
    b.cancel()
    with pytest.raises(InvalidTransitionError):
        b.confirm()


def test_checked_in_cannot_be_cancelled(guest):
    b = _booking(guest)
    b.confirm()
    b.start_stay()
    with pytest.raises(InvalidTransitionError):
        b.cancel()


# ---------- Chain of Responsibility ----------
TODAY = date(2027, 1, 4)


def _ctx(guest, check_in, check_out, guests=1, room=None):
    room = room or ComfortRoom(number="101", base_rate=RATE, id=1)
    booking = (
        BookingBuilder()
        .in_category(room.room_type)
        .for_guest(guest)
        .stay(check_in, check_out)
        .with_guests(guests)
        .build()
    )
    return BookingRequestContext(booking=booking, room=room, today=TODAY)


@pytest.mark.parametrize(
    "check_in, check_out, guests, message",
    [
        (date(2027, 1, 1), date(2027, 1, 5), 1, "past"),
        (date(2027, 1, 10), date(2027, 1, 10), 1, "after check-in"),
        (date(2027, 1, 10), date(2027, 3, 10), 1, "exceed"),
        (date(2027, 1, 10), date(2027, 1, 12), 3, "fits 2"),
    ],
)
def test_chain_rejects_invalid(guest, check_in, check_out, guests, message):
    chain = build_validation_chain(InMemoryBookingRepository())
    with pytest.raises(ValidationError, match=message):
        chain.validate(_ctx(guest, check_in, check_out, guests))


def test_chain_detects_overlap(guest):
    repo = InMemoryBookingRepository()
    existing = _ctx(guest, date(2027, 1, 10), date(2027, 1, 15)).booking
    existing.assign_room(1, "101")
    repo.add(existing)
    chain = build_validation_chain(repo)
    with pytest.raises(ValidationError, match="already booked"):
        chain.validate(_ctx(guest, date(2027, 1, 14), date(2027, 1, 16)))
    chain.validate(_ctx(guest, date(2027, 1, 15), date(2027, 1, 17)))  # выезд в день заезда — ок


# ---------- Stay type: «Ночь» и «Сутки» ----------
def test_day_rate_is_2_2_times_night():
    assert StayType.NIGHT.multiplier() == Decimal("1")
    assert StayType.DAY.multiplier() == Decimal("2.2")
    assert (StayType.NIGHT.check_in_time, StayType.NIGHT.check_out_time) == ("20:00", "10:00")
    assert (StayType.DAY.check_in_time, StayType.DAY.check_out_time) == ("12:00", "12:00")


# ---------- Strategy: подбор номера ----------
def _rooms(*numbers):
    return [ComfortRoom(number=n, base_rate=RATE, id=i) for i, n in enumerate(numbers, start=1)]


def _booked(guest, room_id, check_in, check_out):
    b = BookingBuilder().in_category(RoomType.COMFORT).for_guest(guest).stay(check_in, check_out).build()
    b.assign_room(room_id, str(room_id))
    return b


def test_first_free_takes_lowest_free_number(guest):
    rooms = _rooms("101", "102", "103")
    taken = {1: [_booked(guest, 1, date(2027, 1, 10), date(2027, 1, 12))]}
    chosen = FirstFreeAllocation().choose(rooms, taken, date(2027, 1, 11), date(2027, 1, 13))
    assert chosen.number == "102"


def test_best_fit_fills_gaps(guest):
    """Бронь на 12–14 лучше поставить в 102, где она стыкуется с бронью 10–12, чем в пустой 101."""
    rooms = _rooms("101", "102")
    taken = {2: [_booked(guest, 2, date(2027, 1, 10), date(2027, 1, 12))]}
    chosen = BestFitAllocation().choose(rooms, taken, date(2027, 1, 12), date(2027, 1, 14))
    assert chosen.number == "102"


def test_allocation_returns_none_when_full(guest):
    rooms = _rooms("101")
    taken = {1: [_booked(guest, 1, date(2027, 1, 10), date(2027, 1, 12))]}
    assert BestFitAllocation().choose(rooms, taken, date(2027, 1, 11), date(2027, 1, 12)) is None
