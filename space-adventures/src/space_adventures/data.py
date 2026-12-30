"""Synthetic travellers, departures, and bookings for the offline sample.

Everything here is invented. Names, ages, medical flags, launch dates, and
booking ids are test fixtures only; no real customer data is represented.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional, Tuple

__all__ = [
    "Booking",
    "Departure",
    "Traveller",
    "synthetic_bookings",
    "synthetic_departures",
    "synthetic_travellers",
]


@dataclass(frozen=True)
class Traveller:
    traveller_id: str
    name: str
    age: int
    medical_clearance: bool

    def summary(self) -> Dict[str, object]:
        return {
            "traveller_id": self.traveller_id,
            "name": self.name,
            "age": self.age,
            "medical_clearance": self.medical_clearance,
        }


@dataclass
class Departure:
    departure_id: str
    destination_id: str
    date: date
    capacity: int
    seats_booked: int = 0

    @property
    def seats_available(self) -> int:
        return max(0, self.capacity - self.seats_booked)

    def summary(self) -> Dict[str, object]:
        return {
            "departure_id": self.departure_id,
            "destination_id": self.destination_id,
            "date": self.date.isoformat(),
            "capacity": self.capacity,
            "seats_available": self.seats_available,
        }


@dataclass
class Booking:
    booking_id: str
    customer_id: str
    destination_id: str
    departure_id: str
    departure_date: date
    traveller_ids: Tuple[str, ...]
    total_credits: int
    status: str
    created_on: date
    history: List[Dict[str, object]] = field(default_factory=list)

    def summary(self) -> Dict[str, object]:
        return {
            "booking_id": self.booking_id,
            "customer_id": self.customer_id,
            "destination_id": self.destination_id,
            "departure_id": self.departure_id,
            "departure_date": self.departure_date.isoformat(),
            "traveller_ids": list(self.traveller_ids),
            "total_credits": self.total_credits,
            "status": self.status,
            "created_on": self.created_on.isoformat(),
        }


def synthetic_travellers() -> Dict[str, Traveller]:
    """Return a fresh mapping of synthetic travellers keyed by id."""
    travellers = [
        Traveller("TRV-001", "Zara Vega", 34, True),
        Traveller("TRV-002", "Milo Orbit", 14, False),
        Traveller("TRV-003", "Nova Patel", 29, True),
        Traveller("TRV-004", "Kai Vega", 10, True),
        Traveller("TRV-005", "Imani Flux", 41, True),
        Traveller("TRV-006", "Ada Comet", 22, False),
    ]
    return {t.traveller_id: t for t in travellers}


def synthetic_departures() -> List[Departure]:
    """Return a fresh list of synthetic scheduled departures."""
    rows = [
        # departure_id, destination_id, date, capacity, seats_booked
        ("LNG-0102", "lunar-lagoon", date(2027, 1, 2), 8, 0),
        ("LNG-0108", "lunar-lagoon", date(2027, 1, 8), 8, 2),
        ("LNG-0122", "lunar-lagoon", date(2027, 1, 22), 8, 3),
        ("LNG-0205", "lunar-lagoon", date(2027, 2, 5), 8, 0),
        ("LNG-0219", "lunar-lagoon", date(2027, 2, 19), 8, 8),
        ("TIT-0115", "titan-ice-caves", date(2027, 1, 15), 6, 0),
        ("TIT-0129", "titan-ice-caves", date(2027, 1, 29), 6, 2),
        ("EUR-0112", "europa-thermal-spa", date(2027, 1, 12), 12, 3),
        ("EUR-0126", "europa-thermal-spa", date(2027, 1, 26), 12, 3),
        ("EUR-0209", "europa-thermal-spa", date(2027, 2, 9), 12, 1),
    ]
    return [Departure(*row) for row in rows]


def synthetic_bookings() -> Dict[str, Booking]:
    """Return a fresh mapping of synthetic existing bookings."""
    rows = [
        # booking_id, customer_id, destination_id, departure_id, date, travellers, total, status, created
        (
            "BK-1001",
            "TRV-001",
            "lunar-lagoon",
            "LNG-0122",
            date(2027, 1, 22),
            ("TRV-001", "TRV-004"),
            2400,
            "confirmed",
            date(2026, 12, 1),
        ),
        (
            "BK-1002",
            "TRV-002",
            "lunar-lagoon",
            "LNG-0122",
            date(2027, 1, 22),
            ("TRV-002",),
            1200,
            "confirmed",
            date(2026, 12, 5),
        ),
        (
            "BK-1003",
            "TRV-003",
            "europa-thermal-spa",
            "EUR-0209",
            date(2027, 2, 9),
            ("TRV-003",),
            2400,
            "confirmed",
            date(2026, 12, 8),
        ),
        (
            "BK-1004",
            "TRV-001",
            "titan-ice-caves",
            "TIT-0129",
            date(2027, 1, 29),
            ("TRV-001", "TRV-003"),
            4800,
            "confirmed",
            date(2026, 12, 10),
        ),
        (
            "BK-1005",
            "TRV-003",
            "europa-thermal-spa",
            "EUR-0126",
            date(2027, 1, 26),
            ("TRV-003", "TRV-001", "TRV-005"),
            7200,
            "confirmed",
            date(2026, 12, 12),
        ),
        (
            "BK-1006",
            "TRV-002",
            "lunar-lagoon",
            "LNG-0108",
            date(2027, 1, 8),
            ("TRV-002",),
            1200,
            "confirmed",
            date(2026, 12, 15),
        ),
        (
            "BK-1007",
            "TRV-001",
            "lunar-lagoon",
            "LNG-0205",
            date(2027, 2, 5),
            ("TRV-001",),
            1200,
            "cancelled",
            date(2026, 11, 20),
        ),
    ]
    bookings: Dict[str, Booking] = {}
    for row in rows:
        booking = Booking(
            booking_id=row[0],
            customer_id=row[1],
            destination_id=row[2],
            departure_id=row[3],
            departure_date=row[4],
            traveller_ids=row[5],
            total_credits=row[6],
            status=row[7],
            created_on=row[8],
        )
        booking.history.append(
            {
                "event": "created",
                "on": booking.created_on.isoformat(),
                "departure_date": booking.departure_date.isoformat(),
                "note": "synthetic seed booking",
            }
        )
        bookings[booking.booking_id] = booking
    return bookings
