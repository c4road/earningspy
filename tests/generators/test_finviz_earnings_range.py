"""Earnings date-range screen: the filter code, an empty range, and a range Finviz ignored."""
import pandas as pd
import pytest

import earningspy.generators.finviz.data as data_module
from earningspy.calendars.earnings import EarningSpy
from earningspy.generators.finviz.data import earnings_range_filter, get_stocks_by_earnings_range
from earningspy.generators.finviz.helper_functions.error_handling import EarningsRangeIgnored, NoResults


def _screen(dates):
    return pd.DataFrame({"EARNINGS_DATE": pd.to_datetime(dates), "Ticker": [f"T{i}" for i in range(len(dates))]},
                        index=[f"T{i}" for i in range(len(dates))])


def test_the_filter_code_is_month_day_year_joined_by_x():
    assert earnings_range_filter("2026-12-07", "2027-01-03") == "earningsdate_12-07-2026x01-03-2027"


def test_a_range_that_ends_before_it_starts_is_refused():
    with pytest.raises(ValueError):
        earnings_range_filter("2026-12-07", "2026-12-01")


def test_rows_inside_the_range_are_returned(monkeypatch):
    seen = {}
    def fake(code, log_url=False):
        seen["code"] = code
        return _screen(["2026-12-07", "2026-12-11"])
    monkeypatch.setattr(data_module, "_get_screener_data", fake)
    got = get_stocks_by_earnings_range("2026-12-07", "2026-12-13")
    assert seen["code"] == "earningsdate_12-07-2026x12-13-2026" and len(got) == 2


def test_a_range_with_no_reporters_is_empty(monkeypatch):
    def fake(code, log_url=False):
        raise NoResults(code)
    monkeypatch.setattr(data_module, "_get_screener_data", fake)
    assert get_stocks_by_earnings_range("2026-12-21", "2026-12-27").empty
    assert EarningSpy.get_earnings_between("2026-12-21", "2026-12-27").empty


def test_a_screen_with_dates_outside_the_range_raises(monkeypatch):
    monkeypatch.setattr(data_module, "_get_screener_data",
                        lambda code, log_url=False: _screen(["2026-12-08", "2026-10-28"]))
    with pytest.raises(EarningsRangeIgnored, match="1 of 2"):
        get_stocks_by_earnings_range("2026-12-07", "2026-12-13")


def test_undated_rows_are_dropped(monkeypatch):
    monkeypatch.setattr(data_module, "_get_screener_data",
                        lambda code, log_url=False: _screen(["2026-12-08", None]))
    assert len(get_stocks_by_earnings_range("2026-12-07", "2026-12-13")) == 1


def test_a_screen_too_long_for_a_range_is_the_range_ignored(monkeypatch):
    from earningspy.generators.finviz.helper_functions.error_handling import RowCapExceeded
    def fake(code, log_url=False):
        raise RowCapExceeded(3422, 1000)
    monkeypatch.setattr(data_module, "_get_screener_data", fake)
    with pytest.raises(EarningsRangeIgnored, match="did not apply the range filter"):
        get_stocks_by_earnings_range("2026-12-07", "2026-12-13")
