"""Airline customer-support tools and mock booking database."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Dict, Literal

from langchain_core.tools import tool

FailureMode = Literal[
    "success",
    "invalid_params",
    "timeout",
    "retry_then_succeed",
]

MOCK_BOOKINGS: Dict[str, Dict[str, str]] = {
    "BK101": {
        "booking_id": "BK101",
        "passenger": "Prashant",
        "origin": "Chennai",
        "destination": "Delhi",
        "flight": "AL-204",
        "date": "2026-12-20",
        "status": "CONFIRMED",
        "fare_class": "Economy Flex",
    },
    "BK102": {
        "booking_id": "BK102",
        "passenger": "Ananya",
        "origin": "Mumbai",
        "destination": "Bengaluru",
        "flight": "AL-412",
        "date": "2026-12-22",
        "status": "CONFIRMED",
        "fare_class": "Economy Saver",
    },
}


@dataclass
class FailureConfig:
    """Controls deterministic failure injection for testing and demos."""

    mode: FailureMode = "success"
    attempt_count: int = 0

    def reset(self) -> None:
        self.attempt_count = 0


# Module-level config so tools can be invoked cleanly by LangChain
_FAILURE_CONFIG = FailureConfig()


def set_failure_mode(mode: FailureMode) -> FailureConfig:
    """Set the active deterministic failure mode and reset attempt counter."""
    _FAILURE_CONFIG.mode = mode
    _FAILURE_CONFIG.reset()
    return _FAILURE_CONFIG


def get_failure_config() -> FailureConfig:
    return _FAILURE_CONFIG


@tool
def lookup_booking(booking_id: str) -> str:
    """Look up an airline booking by booking ID (e.g., BK101)."""
    _FAILURE_CONFIG.attempt_count += 1
    mode = _FAILURE_CONFIG.mode

    if mode == "invalid_params":
        raise ValueError(
            f"Invalid booking_id parameter '{booking_id}': expected format BK<digits>."
        )

    if mode == "timeout":
        time.sleep(0.05)
        raise TimeoutError(
            f"Booking service timed out while looking up '{booking_id}'."
        )

    if mode == "retry_then_succeed" and _FAILURE_CONFIG.attempt_count == 1:
        raise RuntimeError(
            "Transient booking service error on attempt 1 (retryable)."
        )

    booking = MOCK_BOOKINGS.get(booking_id.strip().upper())
    if booking is None:
        raise ValueError(f"Booking '{booking_id}' not found.")

    return json.dumps(booking)


@tool
def reschedule_flight(booking_id: str, new_date: str) -> str:
    """Reschedule an existing airline booking to a new date (YYYY-MM-DD)."""
    booking = MOCK_BOOKINGS.get(booking_id.strip().upper())
    if booking is None:
        raise ValueError(f"Booking '{booking_id}' not found.")
    if not new_date or len(new_date) != 10:
        raise ValueError(f"Invalid date format '{new_date}': expected YYYY-MM-DD.")

    updated = dict(booking)
    updated["date"] = new_date
    updated["status"] = "RESCHEDULED"
    return json.dumps(updated)
