"""Unit tests for virtual-line people counting and duplicate-crossing prevention."""

from __future__ import annotations

from analytics.people_counter import PeopleCounter


def _person(tid: int, cx: float, cy: float, w: float = 60.0, h: float = 160.0) -> dict:
    return {
        "track_id": tid,
        "class_name": "person",
        "confidence": 0.9,
        "bbox": [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2],
    }


def test_entry_and_exit_counting():
    counter = PeopleCounter(
        line=((320.0, 40.0), (320.0, 440.0)),
        cooldown_sec=1.0,
        min_side_margin=200.0,
    )

    # Person #1 starts left of vertical downward line (x < 320 => signed_side > 0), moves right (signed_side < 0)
    # Note: with line (320,40)->(320,440), dx=0, dy=+400, signed=(0)*(y-40)-(400)*(x-320)
    # Left (x=200) -> +48000 (side +1); Right (x=420) -> -40000 (side -1)
    assert counter.update([_person(1, 200, 240)], now=1.0) == []
    ev_out = counter.update([_person(1, 420, 240)], now=1.5)
    assert len(ev_out) == 1
    assert ev_out[0].direction == "EXIT"
    assert counter.exits == 1

    # Person #2 crosses opposite direction (right -> left): ENTRY
    assert counter.update([_person(2, 430, 240)], now=2.0) == []
    ev_in = counter.update([_person(2, 210, 240)], now=2.5)
    assert len(ev_in) == 1
    assert ev_in[0].direction == "ENTRY"
    assert counter.entries == 1
    assert counter.occupancy == 0


def test_prevents_double_counting_on_boundary_jitter():
    counter = PeopleCounter(
        line=((320.0, 40.0), (320.0, 440.0)),
        cooldown_sec=2.0,
        min_side_margin=200.0,
    )

    counter.update([_person(7, 450, 240)], now=10.0)
    ev1 = counter.update([_person(7, 220, 240)], now=10.2)
    assert len(ev1) == 1
    assert counter.entries == 1

    # Rapid jitter back across line within cooldown should NOT count as exit or duplicate entry
    ev_jitter1 = counter.update([_person(7, 360, 240)], now=10.4)
    ev_jitter2 = counter.update([_person(7, 250, 240)], now=10.6)
    assert ev_jitter1 == []
    assert ev_jitter2 == []
    assert counter.entries == 1
    assert counter.exits == 0


def test_reset_clears_totals():
    counter = PeopleCounter(line=((320.0, 40.0), (320.0, 440.0)), cooldown_sec=0.5, min_side_margin=100.0)
    counter.update([_person(3, 450, 240)], now=1.0)
    counter.update([_person(3, 200, 240)], now=1.6)
    assert counter.entries == 1
    assert counter.occupancy == 1
    counter.reset()
    assert counter.entries == 0
    assert counter.exits == 0
    assert counter.occupancy == 0
