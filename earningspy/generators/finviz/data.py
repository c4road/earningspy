"""
Finviz Screener Data Module

This module provides functions to fetch stock screener data from Finviz.com.

Debug Logging Configuration:
To enable detailed debug logging for troubleshooting, configure logging before importing:

    import logging
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    # Enable debug for this module specifically
    logging.getLogger('earningspy.generators.finviz').setLevel(logging.DEBUG)

    # Now import and use
    from earningspy.generators.finviz.data import get_by_earnings_date
    result = get_by_earnings_date('next_week')

This will show detailed logs including:
- HTTP request/response details
- HTML parsing progress
- Selector matching results
- Any scraping issues or failures
"""

import logging
import pandas as pd
from urllib.parse import parse_qs, unquote_plus, urlparse
from earningspy.generators.finviz.screener import Screener
from earningspy.generators.finviz.helper_functions.request_functions import _create_session
from pprint import pprint as pp
from earningspy.generators.finviz.constants import (
    CUSTOM_TABLE_ALL_FIELDS_NEW,
    CUSTOM_TABLE_FIELDS_ON_URL,
    TICKER_KEY,
    VALID_SCOPES_EARNING_SCOPES,
    FINVIZ_COLUMN_RENAMES,
    FINVIZ_KNOWN_ABSENT_COLUMNS,
)
from earningspy.generators.finviz.helper_functions.error_handling import (
    FinvizColumnMismatch,
    EarningsRangeIgnored,
    FinvizPartitionShortfall,
    NoResults,
    RowCapExceeded,
)
from earningspy.common.constants import FINVIZ_EARNINGS_DATE_KEY
from earningspy.generators.finviz.utils import finviz_data_preprocessor

logger = logging.getLogger(__name__)


FINVIZ_URL = "https://finviz.com/screener.ashx?v=152&f={}&{}&o={}"


def get_available_filters(filter_category=None, show_raw=False):
    """Get available filter options from Finviz screener.

    Args:
        filter_category: Specific category to show (e.g., 'technical', 'fundamental')
        show_raw: If True, pretty-print all filters

    Returns:
        Dict of filters for the category, or None if showing all categories
    """
    filters = Screener.load_filter_dict()
    if show_raw:
        pp(Screener.load_filter_dict())
        return
    if not filter_category:
        for category in Screener.load_filter_dict().keys():
            logger.info(f'{category}')
        return
    return filters.get(filter_category)


def _format_finviz_url_for_logging(full_query_url):
    """Format a Finviz query URL into a readable, multi-line log string."""
    parsed = urlparse(full_query_url)
    query_params = parse_qs(parsed.query, keep_blank_values=True)

    lines = [f"Finviz query: {parsed.scheme}://{parsed.netloc}{parsed.path}", "Query parameters:"]
    for key in sorted(query_params):
        values = [unquote_plus(value) for value in query_params[key]]
        decoded = ", ".join(values)
        if len(decoded) > 120 and ',' in decoded:
            decoded = ",\n      ".join(values)
            decoded = f"\n      {decoded}"
        if decoded == "":
            decoded = "<empty>"
        lines.append(f"  {key} = {decoded}")

    return "\n".join(lines)


EXCHANGE_FILTERS = ("exch_nasd", "exch_nyse", "exch_amex")
MAX_UNREACHED_ROW_SHARE = 0.01


def _fetch_by_exchange(filter_string, sort_column, total_rows, session):
    """Fetch a screen too long for one request by reading each exchange on its own.

    Finviz lists a few names on no exchange its filter offers, so a small shortfall is
    logged. A larger one means the partition no longer covers the screen, and it raises
    rather than return a silently partial universe.
    """
    rows_by_ticker = {}
    for exchange in EXCHANGE_FILTERS:
        url = _screener_url(f"{filter_string},{exchange}", sort_column)
        try:
            stocks = Screener.init_from_url(url, session=session)
        except NoResults:
            continue
        for stock in stocks:
            rows_by_ticker.setdefault(stock.get(TICKER_KEY), stock)

    rows = list(rows_by_ticker.values())
    missing = total_rows - len(rows)
    if missing > MAX_UNREACHED_ROW_SHARE * total_rows:
        raise FinvizPartitionShortfall(filter_string, len(rows), total_rows)
    if missing > 0:
        logger.warning(f"Fetched {len(rows)} of {total_rows} rows of {filter_string}: "
                       f"{missing} are on no exchange the filter offers")
    return rows


def _screener_url(filter_param, sort_column):
    return f"https://finviz.com/screener.ashx?v=152&f={filter_param}&{CUSTOM_TABLE_FIELDS_ON_URL}&o={sort_column}"


def _get_screener_data(filter_string=None, sort_column='marketcap', full_query_url=None, log_url=False):
    """Fetch screener data from Finviz with connection pooling and timeout.

    Args:
        filter_string: Filter string (e.g., 'earningsdate_nextweek')
        sort_column: Sort column (default 'marketcap')
        full_query_url: Full query URL (overrides filter_string+sort_column)
        log_url: Log the full Finviz URL

    Returns:
        DataFrame with screener results
    """
    if not full_query_url:
        filter_param = filter_string or ""
        custom_fields = CUSTOM_TABLE_FIELDS_ON_URL
        full_query_url = _screener_url(filter_param, sort_column)

    if log_url:
        logger.info(_format_finviz_url_for_logging(full_query_url))

    logger.info(f"Fetching Finviz screener data (filters={filter_string}, order={sort_column})")
    
    session = _create_session()
    try:
        try:
            stock_list = Screener.init_from_url(full_query_url, session=session)
        except RowCapExceeded as exceeded:
            if not filter_string:
                raise
            logger.info(f"{exceeded} Reading each exchange on its own")
            stock_list = _fetch_by_exchange(filter_string, sort_column, exceeded.total_rows, session)
        logger.info(f"Fetched {len(stock_list)} stocks from Finviz")
    finally:
        session.close()
    
    data = pd.DataFrame(index=CUSTOM_TABLE_ALL_FIELDS_NEW)
    for stock in stock_list:
        ticker = stock.get(TICKER_KEY)
        ticker_data = pd.DataFrame(index=CUSTOM_TABLE_ALL_FIELDS_NEW)
        for key, value in stock.items():
            if key in CUSTOM_TABLE_ALL_FIELDS_NEW:
                ticker_data.loc[key, ticker] = value
        data = pd.concat([data, ticker_data], axis=1)

    # A raw value Finviz shows as "-" is still the string "-" here; NaN means
    # the column's header label never matched, so it is missing on every row.
    # An empty screen has no rows to judge by.
    missing = [col for col in CUSTOM_TABLE_ALL_FIELDS_NEW
               if col not in FINVIZ_KNOWN_ABSENT_COLUMNS and data.loc[col].isna().all()
               ] if data.shape[1] else []
    if missing:
        raise FinvizColumnMismatch(missing)

    return finviz_data_preprocessor(data)


def get_stocks_by_earnings_date(time_period, log_url=False):
    """Get stocks filtered by earnings date.

    Args:
        time_period: Time period for earnings ('last_week', 'this_week', 'next_week',
                    'today_bmo', 'yesterday_amc', 'today', 'this_month')
        log_url: Whether to log the full Finviz URL

    Returns:
        DataFrame with stocks matching the earnings date filter

    Raises:
        ValueError: If time_period is not valid
    """
    if time_period not in VALID_SCOPES_EARNING_SCOPES:
        raise ValueError(f"Invalid time_period '{time_period}'. Valid options: {VALID_SCOPES_EARNING_SCOPES}")

    # Map time periods to Finviz filter codes
    earnings_filters = {
        'last_week': 'earningsdate_prevweek',
        'this_week': 'earningsdate_thisweek',
        'next_week': 'earningsdate_nextweek',
        'today_bmo': 'earningsdate_todaybefore',
        'yesterday_amc': 'earningsdate_yesterdayafter',
        'today': 'earningsdate_today',
        'this_month': 'earningsdate_thismonth'
    }

    filter_code = earnings_filters[time_period]
    return _get_screener_data(filter_code, log_url=log_url)


def earnings_range_filter(start, end):
    """Finviz filter code for earnings dates from ``start`` to ``end``, both included."""
    start, end = pd.Timestamp(start).normalize(), pd.Timestamp(end).normalize()
    if end < start:
        raise ValueError(f"Earnings range ends ({end.date()}) before it starts ({start.date()})")
    return f"earningsdate_{start:%m-%d-%Y}x{end:%m-%d-%Y}"


def get_stocks_by_earnings_range(start, end, log_url=False):
    """Stocks whose earnings date falls from ``start`` to ``end``, both included.

    Finviz lists only dates a company has confirmed. A range with no reporters
    returns an empty frame. Finviz answers a filter it does not recognise with the
    whole market, so every dated row must fall inside the range, or the fetch
    raises ``EarningsRangeIgnored`` rather than return the wrong universe.

    Returns the screener frame, like the scope fetches.
    """
    filter_code = earnings_range_filter(start, end)
    try:
        data = _get_screener_data(filter_code, log_url=log_url)
    except NoResults:
        return pd.DataFrame()
    except (RowCapExceeded, FinvizPartitionShortfall) as exc:
        # No range of reporters is this long; a screen this long is the whole market.
        raise EarningsRangeIgnored(filter_code, None, None, detail=str(exc)) from exc
    if data.empty or FINVIZ_EARNINGS_DATE_KEY not in data.columns:
        return data
    dates = pd.to_datetime(data[FINVIZ_EARNINGS_DATE_KEY], errors="coerce").dt.normalize()
    lo, hi = pd.Timestamp(start).normalize(), pd.Timestamp(end).normalize()
    outside = dates.notna() & ~dates.between(lo, hi)
    if outside.any():
        raise EarningsRangeIgnored(filter_code, int(outside.sum()), len(data))
    undated = int(dates.isna().sum())
    if undated:
        logger.warning(f"{filter_code}: dropped {undated} row(s) with no earnings date")
        data = data[dates.notna()]
    return data


def get_stocks_by_tickers(ticker_list, sort_column='marketcap'):
    """Get stock data for specific tickers.

    Args:
        ticker_list: List of ticker symbols (e.g., ['AAPL', 'GOOGL'])
        sort_column: Column to sort by (default 'marketcap')

    Returns:
        DataFrame with data for the specified tickers
    """
    ticker_string = ','.join(ticker_list)
    ticker_url = f'https://finviz.com/screener.ashx?t={ticker_string}&{CUSTOM_TABLE_FIELDS_ON_URL}&o={sort_column}'
    return _get_screener_data(full_query_url=ticker_url)


# Backward compatibility aliases
def get_filters(sub_category=None, raw=False):
    """Legacy function name - use get_available_filters instead."""
    return get_available_filters(sub_category, raw)


def get_by_earnings_date(scope, print_url=False):
    """Legacy function name - use get_stocks_by_earnings_date instead."""
    return get_stocks_by_earnings_date(scope, print_url)


def get_by_tickers(tickers, order='marketcap'):
    """Legacy function name - use get_stocks_by_tickers instead."""
    return get_stocks_by_tickers(tickers, order)
