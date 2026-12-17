"""M1.3: Koordinaten- und Zahleneingabe."""

import math

import pytest

from openmill.core.coords import eval_number, parse_point
from openmill.core.vec import Vec2

ZERO = Vec2(0, 0)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("420/3", 140.0),
        ("35-2*0,5", 34.0),
        ("35-2*0.5", 34.0),
        ("sqrt(2)", math.sqrt(2)),
        ("2^3", 8.0),
        ("-(3+4)*2", -14.0),
        ("sin(30)", 0.5),
        ("2*pi", 2 * math.pi),
        (" 12,5 ", 12.5),
    ],
)
def test_eval_number(text: str, expected: float) -> None:
    assert eval_number(text) == pytest.approx(expected)


@pytest.mark.parametrize(
    "text", ["", "abc", "1/0", "sqrt(-1)", "__import__('os')", "1,,2", "foo(2)", "True"]
)
def test_eval_number_invalid_german_message(text: str) -> None:
    with pytest.raises(ValueError) as info:
        eval_number(text)
    msg = str(info.value)
    assert any(word in msg for word in ("Eingabe", "Zahl", "Division", "Unbekannt", "berechnen"))


def test_absolute_point() -> None:
    assert parse_point("30,40", None, ZERO) == Vec2(30, 40)


def test_relative_point_from_last() -> None:
    assert parse_point("@10,0", Vec2(5, 5), ZERO) == Vec2(15, 5)


def test_relative_without_last_uses_rel_zero() -> None:
    assert parse_point("@10,0", None, Vec2(1, 2)) == Vec2(11, 2)


def test_polar_relative() -> None:
    p = parse_point("@50<90", Vec2(7, 3), ZERO)
    assert p.almost_equal(Vec2(7, 53))


def test_polar_absolute() -> None:
    assert parse_point("10<0", Vec2(5, 5), ZERO).almost_equal(Vec2(10, 0))


def test_dotdot_short_form() -> None:
    assert parse_point("10..20", Vec2(1, 1), ZERO) == Vec2(11, 21)


def test_semicolon_allows_decimal_comma() -> None:
    assert parse_point("12,5;40", None, ZERO) == Vec2(12.5, 40)


def test_expressions_in_point() -> None:
    assert parse_point("@100/2,0", Vec2(0, 0), ZERO) == Vec2(50, 0)


@pytest.mark.parametrize("text", ["", "30", "1,2,3", "@<90", "x,y", "@50<"])
def test_invalid_points(text: str) -> None:
    with pytest.raises(ValueError):
        parse_point(text, None, ZERO)


def test_ambiguous_comma_message() -> None:
    with pytest.raises(ValueError, match="mehrdeutig"):
        parse_point("12,5,40", None, ZERO)
