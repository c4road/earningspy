from earningspy.generators.finviz.config import connection_settings


class NoResults(Exception):
    """ Raise when there are no results found. """

    def __init__(self, query):
        super(NoResults, self).__init__(f"No results found for query: {query}")


class InvalidTableType(Exception):
    """ Raise when the given table type is invalid. """

    def __init__(self, arg):
        super(InvalidTableType, self).__init__(f"Invalid table type called: {arg}")


class TooManyRequests(Exception):
    """ Raise when HTTP request fails because too many requests were sent to FinViz at once. """

    def __init__(self, arg):
        super(TooManyRequests, self).__init__(f"Too many HTTP requests at once: {arg}")


class InvalidPortfolioID(Exception):
    """ Raise when the given portfolio id is invalid. """

    def __int__(self, portfolio_id):
        super(InvalidPortfolioID, self).__init__(
            f"Invalid portfolio with ID: {portfolio_id}"
        )


class NonexistentPortfolioName(Exception):
    """ Raise when the given portfolio name is nonexistent. """

    def __init__(self, name):
        super(NonexistentPortfolioName, self).__init__(
            f"Nonexistent portfolio with name: {name}"
        )


class NoPortfolio(Exception):
    """ Raise when the user has not created a portfolio. """

    def __int__(self, func_name):
        super(NoPortfolio, self).__init__(
            "Function ({func_name}) cannot be called because "
            "there is no existing portfolio."
        )


class InvalidTicker(Exception):
    """ Raise when the given ticker is nonexistent or unavailable on FinViz.  """

    def __init__(self, ticker):
        super(InvalidTicker, self).__init__(
            f"Unable to find {ticker} since it is non-existent or unavailable on FinViz."
        )


class ConnectionTimeout(Exception):
    """ The request has timed out while trying to connect to the remote server. """

    def __init__(self, webpage_link):
        super(ConnectionTimeout, self).__init__(
            f'Connection timed out after {connection_settings["CONNECTION_TIMEOUT"]} while trying to reach {webpage_link}'
        )


class RowCapExceeded(Exception):
    """ Raise when a screen has more rows than Finviz lets anonymous users reach. """

    def __init__(self, total_rows, cap):
        self.total_rows = total_rows
        super(RowCapExceeded, self).__init__(
            f"Screen has {total_rows} rows, but Finviz serves anonymous users only the "
            f"first {cap} rows in each sort direction ({2 * cap} total). Narrow the filters."
        )


class EarningsRangeIgnored(Exception):
    """ Raise when an earnings date-range screen returns dates outside the range. """

    def __init__(self, filter_string, outside, total_rows, detail=None):
        found = (f"returned {outside} of {total_rows} rows outside its date range" if detail is None
                 else f"is too long for a date range ({detail})")
        super(EarningsRangeIgnored, self).__init__(
            f"Screen {filter_string} {found}: Finviz did not apply the range filter."
        )


class FinvizPartitionShortfall(Exception):
    """ Raise when reading a long screen exchange by exchange misses too many of its rows. """

    def __init__(self, filter_string, fetched, total_rows):
        super(FinvizPartitionShortfall, self).__init__(
            f"Screen {filter_string} has {total_rows} rows, but its exchanges returned only {fetched}."
        )


class FinvizColumnMismatch(Exception):
    """ Raise when requested Finviz columns come back missing for every row. """

    def __init__(self, columns):
        self.columns = columns
        super(FinvizColumnMismatch, self).__init__(
            f"Finviz column mismatch: {len(columns)} column(s) missing from every row: "
            f"{columns}. Finviz likely renamed, removed or re-labelled them. Check the "
            f"grid header parsing, FINVIZ_COLUMN_RENAMES and CUSTOM_TABLE_ALL_FIELDS_NEW."
        )
