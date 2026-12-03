import copy

import pytest
from pydantic import ValidationError

import fennec as fn


def _bad(raw, edit, match):
    d = copy.deepcopy(raw)
    edit(d)
    with pytest.raises(ValidationError, match=match):
        fn.load(d)


def test_example_loads(project):
    assert project.zones[0].net_floor_area_m2 == 450


def test_windows_larger_than_wall(raw):
    _bad(raw, lambda d: d["zones"][0]["surfaces"][0]["windows"][0].update(area_m2=200), "window area")


def test_unknown_construction(raw):
    _bad(raw, lambda d: d["zones"][0]["surfaces"][0].update(construction="nope"), "unknown opaque construction")


def test_profile_needs_24_values(raw):
    _bad(raw, lambda d: d["use_profiles"][0]["lighting"].update(weekday=[0.5] * 23), "24 hourly values")


def test_setpoint_order(raw):
    _bad(raw, lambda d: d["zones"][0]["setpoints"].update(cooling_C=18), "heating_setback <= heating")


def test_ground_needs_perimeter(raw):
    _bad(raw, lambda d: d["zones"][0]["surfaces"][4].update(boundary="ground"), "ground_exposed_perimeter_m")


def test_leap_calendar_year(raw):
    _bad(raw, lambda d: d["run"].update(calendar_year=2024), "leap year")


def test_saturday_defaults_to_sunday(project):
    from fennec.model import DayProfile
    p = DayProfile(weekday=[1.0] * 24, sunday=[0.0] * 24)
    assert p.day("saturday") == [0.0] * 24


def test_json_schema():
    assert "zones" in fn.io.json_schema()["properties"]
