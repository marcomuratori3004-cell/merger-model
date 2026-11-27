import math
from pathlib import Path

import pytest

from merger.model import MergerInputs, run_merger, sensitivity

EXAMPLE = Path(__file__).parents[1] / "examples" / "project_harbor.json"


@pytest.fixture
def inp():
    return MergerInputs.from_json(EXAMPLE)


def test_sources_equal_uses(inp):
    su = run_merger(inp).sources_uses
    assert math.isclose(su.loc[su.Side == "Sources", "Amount"].sum(), su.loc[su.Side == "Uses", "Amount"].sum())


def test_all_stock_no_synergies_follows_pe_rule(inp):
    """With 100% stock, no synergies and no PPA, deal is accretive iff acquirer P/E > offer P/E."""
    r = run_merger(inp, pct_stock=1.0, pct_cash_on_hand=0.0, synergies_run_rate=0.0, advisory_fees=0.0,
                   intangibles_pct_of_premium=0.0, refinance_target_debt=False)
    acc = r.pro_forma.loc["Accretion / (dilution) %"].iloc[0]
    offer_pe, acq_pe = r.transaction["Offer P/E (Y1)"], r.transaction["Acquirer P/E (Y1)"]
    assert (acc > 0) == (acq_pe > offer_pe)
    # and the pro forma EPS equals combined NI / combined shares exactly
    a, t = inp.acquirer, inp.target
    expected = (a.net_income[0] + t.net_income[0]) / (a.diluted_shares + r.transaction["New shares issued (m)"])
    assert math.isclose(r.pro_forma.loc["Pro forma EPS"].iloc[0], expected)


def test_breakeven_synergies_give_zero_accretion(inp):
    r = run_merger(inp)
    be = r.pro_forma.loc["Pre-tax synergies to break even"].iloc[0]
    phase = inp.deal.synergy_phase_in[0]
    r2 = run_merger(inp, synergies_run_rate=be / phase)
    assert math.isclose(r2.pro_forma.loc["Accretion / (dilution) %"].iloc[0], 0.0, abs_tol=1e-12)


def test_higher_premium_more_dilutive(inp):
    s = sensitivity(inp, "offer_premium", [0.1, 0.3, 0.5], "pct_stock", [0.5])
    col = s.iloc[:, 0].tolist()
    assert col == sorted(col, reverse=True)


def test_goodwill_ppa(inp):
    p = run_merger(inp).ppa
    assert math.isclose(p["Goodwill"], p["Excess purchase price"] - p["Identified intangibles write-up"]
                        + p["Deferred tax liability on write-up"])


def test_ownership_sums_to_one(inp):
    assert math.isclose(run_merger(inp).ownership.sum(), 1.0)


def test_invalid_mix_rejected(inp):
    with pytest.raises(ValueError):
        run_merger(inp, pct_stock=0.9, pct_cash_on_hand=0.2)


def test_cash_limit_enforced(inp):
    with pytest.raises(ValueError):
        run_merger(inp, pct_stock=0.0, pct_cash_on_hand=1.0)
