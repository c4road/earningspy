from __future__ import annotations

from typing import Any, List, Optional

import pandas as pd
from earningspy.generators.finviz.data import (
    get_by_earnings_date, 
    get_by_tickers, 
    get_filters,
    get_stocks_by_earnings_range,
)

from earningspy.calendars.utils import calendar_pre_formatter, days_left
from earningspy.common.constants import (  
    FINVIZ_EARNINGS_DATE_KEY,
    DAYS_LEFT_KEY,
)

class EarningSpy:

    @classmethod
    def filters(cls, *args: Any, **kwargs: Any) -> Any:
        return get_filters(*args, **kwargs)

    @classmethod
    def get_calendar(
        cls,
        sector: Optional[str] = None,
        industry: Optional[str] = None,
        index: Optional[str] = None,
        future_only: bool = True,
    ) -> pd.DataFrame:

        finviz_data = cls.get_finviz(sector=sector, 
                                     industry=industry, 
                                     index=index)

        finviz_data = cls._arrange(finviz_data)
        if future_only:
            finviz_data = finviz_data[finviz_data[DAYS_LEFT_KEY] >= 0]
        return finviz_data


    @classmethod
    def get_this_week_earnings(cls, print_url: bool = False) -> pd.DataFrame:
        data = get_by_earnings_date(scope="this_week", print_url=print_url)
        return cls._arrange(data)

    @classmethod
    def get_previous_week_earnings(cls, print_url: bool = False) -> pd.DataFrame:
        data = get_by_earnings_date(scope="last_week", print_url=print_url)
        return cls._arrange(data)

    @classmethod
    def get_next_week_earnings(cls, print_url: bool = False) -> pd.DataFrame:
        data = get_by_earnings_date(scope="next_week", print_url=print_url)
        return cls._arrange(data)

    @classmethod
    def get_this_month_earnings(cls, print_url: bool = False) -> pd.DataFrame:
        data = get_by_earnings_date(scope="this_month", print_url=print_url)
        return cls._arrange(data)

    @classmethod
    def get_earnings_between(cls, start, end, print_url: bool = False) -> pd.DataFrame:
        """Confirmed earnings from ``start`` to ``end``, both included; empty when none."""
        data = get_stocks_by_earnings_range(start, end, log_url=print_url)
        if data.empty:
            return pd.DataFrame(columns=[DAYS_LEFT_KEY]).rename_axis(FINVIZ_EARNINGS_DATE_KEY)
        return cls._arrange(data)

    @classmethod
    def get_today_bmo(cls, print_url: bool = False) -> pd.DataFrame:
        data = get_by_earnings_date(scope="today_bmo", print_url=print_url)
        return cls._arrange(data)

    @classmethod
    def get_yesterday_amc(cls, print_url: bool = False) -> pd.DataFrame:
        data = get_by_earnings_date(scope="yesterday_amc", print_url=print_url)
        return cls._arrange(data)
    
    @classmethod
    def get_by_tickers(cls, tickers: List[str]) -> pd.DataFrame:
        """
        Get earnings data for a list of tickers.
        """
        if not isinstance(tickers, list):
            raise ValueError("tickers must be a list of strings")
        
        data = get_by_tickers(tickers)
        return cls._arrange(data)

    @classmethod
    def _check_missing_dates(cls, finviz_data: pd.DataFrame) -> None:
        missing_count = finviz_data.index.to_series().apply(
            lambda row: isinstance(row, pd._libs.tslibs.nattype.NaTType) or pd.isna(row) or row is None
        ).sum()
        if missing_count > 0:
            print(f"[WARNING] Found {missing_count} missing earnings dates in the data.")

    @classmethod
    def _compute_days_left(cls, finviz_data: pd.DataFrame) -> pd.DataFrame:
        
        cls._check_missing_dates(finviz_data)
        finviz_data[DAYS_LEFT_KEY] = finviz_data.apply(lambda row: days_left(row), axis=1)
        return finviz_data

    @classmethod
    def _arrange(cls, data: pd.DataFrame) -> pd.DataFrame:
        data = data.set_index(FINVIZ_EARNINGS_DATE_KEY, drop=True)
        data = data.sort_index(ascending=False)
        data = cls._compute_days_left(data)
        return calendar_pre_formatter(data)
