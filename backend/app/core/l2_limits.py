"""The fixed limits the Level 2 workload board and watchlist use. Change a number here and nowhere else."""

# A case is "due soon" when it is not overdue yet and its time target is at most this many days away.
DUE_SOON_DAYS = 3

# A bus or an operator is on the watchlist with at least this many complaints in the last REPEAT_MONTHS months.
REPEAT_COMPLAINTS = 5
REPEAT_MONTHS = 12
