# UML-диаграммы

Диаграммы в Mermaid: GitHub рендерит их автоматически. Картинку для отчёта можно получить на https://mermaid.live.

## 1. Общая архитектура

```mermaid
flowchart LR
    Client[Клиент / Swagger] --> API[FastAPI routes]
    API --> Facade[BookingFacade<br/>Facade]
    Facade --> Factory[RoomCreator<br/>Factory Method]
    Facade --> Builder[BookingBuilder<br/>Builder]
    Facade --> Chain[Validator chain<br/>Chain of Responsibility]
    Facade --> Strategy[PricingStrategy<br/>Strategy]
    Facade --> Decorator[ExtraDecorator<br/>Decorator]
    Facade --> Adapter[PaymentGateway<br/>Adapter]
    Facade --> Bus[EventBus<br/>Observer]
    Facade --> Repo[(Repositories)]
    Builder --> Booking[Booking + State]
    Bus --> Email[EmailNotifier]
    Bus --> Sms[SmsNotifier]
    Bus --> Audit[AuditLog]
    Adapter --> Kaspi[KaspiPayClient]
    Adapter --> Global[GlobalPayApi]
```

## 2. Factory Method

```mermaid
classDiagram
    class Room {
        <<abstract>>
        number
        base_rate
        room_type
        capacity
        amenities
    }
    class ComfortRoom
    class SuperiorRoom
    class DeluxeRoom
    class PresidentialSuite
    Room <|-- ComfortRoom
    Room <|-- SuperiorRoom
    Room <|-- DeluxeRoom
    Room <|-- PresidentialSuite
    class RoomCreator {
        <<abstract>>
        +create_room()* Room
        +register() Room
    }
    RoomCreator <|-- ComfortRoomCreator
    RoomCreator <|-- SuperiorRoomCreator
    RoomCreator <|-- DeluxeRoomCreator
    RoomCreator <|-- PresidentialSuiteCreator
    ComfortRoomCreator ..> ComfortRoom : creates
    SuperiorRoomCreator ..> SuperiorRoom : creates
    DeluxeRoomCreator ..> DeluxeRoom : creates
    PresidentialSuiteCreator ..> PresidentialSuite : creates
```

## 3. State — жизненный цикл брони

```mermaid
stateDiagram-v2
    [*] --> Pending : create_booking
    Pending --> Confirmed : pay
    Pending --> Cancelled : cancel
    Confirmed --> CheckedIn : check_in
    Confirmed --> Cancelled : cancel + возврат денег
    Pending --> Expired : не оплачена 30 минут
    CheckedIn --> Completed : check_out
    Completed --> [*]
    Cancelled --> [*]
    Expired --> [*]
```

## 4. Strategy + Decorator — расчёт цены

```mermaid
classDiagram
    class PricingStrategy {
        <<interface>>
        +calculate(rate, in, out) Decimal
    }
    PricingStrategy <|.. StandardPricing
    PricingStrategy <|.. WeekendPricing
    PricingStrategy <|.. SeasonalPricing
    PricingStrategy <|.. DynamicPricing

    class PriceComponent {
        <<interface>>
        +total() Decimal
        +breakdown() list
    }
    PriceComponent <|.. StayPrice
    PriceComponent <|.. ExtraDecorator
    ExtraDecorator o--> PriceComponent : wraps
    ExtraDecorator <|-- BreakfastDecorator
    ExtraDecorator <|-- AirportTransferDecorator
    ExtraDecorator <|-- LateCheckoutDecorator
    ExtraDecorator <|-- ParkingDecorator
```

## 5. Adapter — оплата

```mermaid
classDiagram
    class PaymentGateway {
        <<interface>>
        +pay(PaymentRequest) PaymentResult
        +refund(RefundRequest) PaymentResult
    }
    PaymentGateway <|.. KaspiPayAdapter
    PaymentGateway <|.. GlobalPayAdapter
    KaspiPayAdapter --> KaspiPayClient : make_transfer / return_transfer
    GlobalPayAdapter --> GlobalPayApi : charge / create_refund
```

## 6. Observer + Chain of Responsibility

```mermaid
classDiagram
    class EventBus {
        +subscribe(type, listener)
        +publish(event)
    }
    class EventListener {
        <<interface>>
        +handle(event)
    }
    EventBus o--> EventListener
    EventListener <|.. EmailNotifier
    EventListener <|.. SmsNotifier
    EventListener <|.. AuditLog

    class Validator {
        <<abstract>>
        -next
        +set_next(v)
        +validate(ctx)
        +check(ctx)*
    }
    Validator o--> Validator : next
    Validator <|-- DateRangeValidator
    Validator <|-- MaxStayValidator
    Validator <|-- StayTypeValidator
    Validator <|-- CapacityValidator
    Validator <|-- AvailabilityValidator
    Validator <|-- UnpaidLimitValidator
```

## 7. Последовательность: создание и оплата брони

```mermaid
sequenceDiagram
    actor U as Клиент
    participant API
    participant F as BookingFacade
    participant V as Validator chain
    participant P as Strategy+Decorators
    participant G as PaymentAdapter
    participant B as EventBus
    U->>API: POST /bookings
    API->>F: create_booking(draft)
    F->>F: BookingBuilder.build()
    F->>V: validate(ctx)
    F->>P: calculate + apply_extras
    F->>B: publish(BOOKING_CREATED)
    B-->>U: email
    U->>API: POST /bookings/1/pay
    API->>F: pay(1, "kaspi")
    F->>G: pay(request)
    G-->>F: PaymentResult(success)
    F->>F: booking.confirm()  [State]
    F->>B: publish(BOOKING_CONFIRMED)
    B-->>U: email + SMS
```

## 8. Proxy — права доступа

```mermaid
classDiagram
    class BookingOperations {
        <<interface>>
        +get_booking(id)
        +pay(id, provider)
        +cancel(id)
        +check_in(id)
        +check_out(id)
        +list_bookings()
    }
    BookingOperations <|.. BookingFacade : real subject
    BookingOperations <|.. BookingAccessProxy : proxy
    BookingAccessProxy --> BookingFacade : delegates after check
    BookingAccessProxy --> Principal
    class Principal
    Principal <|-- GuestPrincipal : X-Booking-Code
    Principal <|-- AdminPrincipal : Bearer token
```
