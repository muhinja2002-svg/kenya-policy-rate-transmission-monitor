"""pytest setup.

* Creates outputs/ (one test writes a small simulated-data log there).
* Skips every test marked needs_raw (NEEDS RAW FILES) when the cleaned source tables are not present. Those tables are built
  from the raw CBK exports by scripts that are not in this repository, so on a fresh clone the eight marked tests are skipped
  with a visible reason instead of failing.
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CLEANED_TABLES = ["cbk_lending_rates_2022_2026.csv", "cbk_inflation_12m_2022_2026.csv", "cbk_private_credit_2021_2026.csv",
                  "cbk_private_credit_expanded_2021_2026.csv", "cbk_kes_usd_2022_2026.csv", "verified_points.csv"]
REASON = ("NEEDS RAW FILES: needs the cleaned source tables and build_panel.py, which are made from the raw CBK exports "
          "and are not in this repository (see 'Tests' in README.md)")


def pytest_configure(config):
    (ROOT / "outputs").mkdir(exist_ok=True)


def _have_raw_derived_inputs():
    if not all((ROOT / "data-sample" / f).exists() for f in CLEANED_TABLES):
        return False
    try:
        import build_panel  # noqa: F401
    except ImportError:
        return False
    return True


def pytest_collection_modifyitems(config, items):
    if _have_raw_derived_inputs():
        return
    skip = pytest.mark.skip(reason=REASON)
    for item in items:
        if "needs_raw" in item.keywords:
            item.add_marker(skip)
