"""Every number that can be changed without touching the logic."""
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "output"

API_URL = "https://api.sharadar.com/v1.0"

# Prices begin 1997-12-31 and company values 1998-12-01, so 1998 is the first year that can be
# ranked and January 1999 is the first time the picks can be bought.
FIRST_START_YEAR = 1999

N_VALUES = (1, 2, 3, 5, 10, 20, 50)
LOOKBACKS = (20, 15, 10, 5)      # extra periods in the full report, in years
SPY = "SPY"


@dataclass(frozen=True)
class TaxRates:
    short_6m: float = 0.28805        # held 6 months or less
    short: float = 0.2507            # more than 6 months, up to 1 year
    long: float = 0.1807             # more than 1 year
    qualified: float = 0.21805
    nonqualified: float = 0.28805


NO_TAX = TaxRates(0.0, 0.0, 0.0, 0.0, 0.0)


@dataclass(frozen=True)
class Settings:
    start_year: int = FIRST_START_YEAR
    end_year: int = 2026
    initial: float = 20_000.0
    monthly: float = 2_000.0
    cost: float = 0.001              # trading cost, as a share of each trade
    taxes: TaxRates = field(default_factory=TaxRates)
