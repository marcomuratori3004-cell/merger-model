"""M&A merger model: accretion / dilution analysis.

Pro forma net income = acquirer NI + target NI
                       + after-tax synergies (phased in)
                       - after-tax interest on new acquisition debt
                       - after-tax interest income forgone on cash used
                       - after-tax amortisation of acquired intangibles (purchase price allocation)
                       - after-tax amortisation of debt financing fees
Pro forma shares     = acquirer shares + new shares issued to target shareholders
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import List

import pandas as pd


@dataclass
class Company:
    name: str
    share_price: float
    diluted_shares: float               # millions
    net_income: List[float]             # forecast years, millions (standalone, consensus)
    net_debt: float
    ebitda: List[float]
    book_value_of_equity: float = 0.0   # used for goodwill
    cash: float = 0.0

    @property
    def eps(self) -> List[float]:
        return [ni / self.diluted_shares for ni in self.net_income]

    @property
    def market_cap(self) -> float:
        return self.share_price * self.diluted_shares

    @property
    def pe(self) -> float:
        return self.share_price / self.eps[0]


@dataclass
class DealTerms:
    offer_premium: float                # over target's unaffected share price
    pct_stock: float                    # share of equity purchase price paid in acquirer stock
    pct_cash_on_hand: float             # paid from acquirer balance-sheet cash
    # remainder (1 - stock - cash) is funded with new debt
    cost_of_new_debt: float
    interest_on_cash: float             # pre-tax yield forgone on cash used
    tax_rate: float
    refinance_target_debt: bool = True  # target net debt refinanced with new acquisition debt
    synergies_run_rate: float = 0.0     # pre-tax, millions
    synergy_phase_in: List[float] = field(default_factory=lambda: [0.5, 1.0, 1.0])
    integration_costs: List[float] = field(default_factory=list)  # pre-tax, one-off, per year
    intangibles_pct_of_premium: float = 0.30   # share of excess purchase price allocated to intangibles
    intangible_life_years: float = 10.0
    advisory_fees: float = 0.0          # expensed at close, funded with debt
    financing_fee_pct: float = 0.02
    financing_fee_amort_years: float = 5.0
    include_integration_costs: bool = False    # "street" EPS usually excludes one-offs


@dataclass
class MergerInputs:
    acquirer: Company
    target: Company
    deal: DealTerms
    first_year: int

    @classmethod
    def from_json(cls, path: str | Path) -> "MergerInputs":
        raw = json.loads(Path(path).read_text())
        return cls(Company(**raw["acquirer"]), Company(**raw["target"]), DealTerms(**raw["deal"]),
                   raw["first_year"])

    @property
    def years(self) -> int:
        return len(self.acquirer.net_income)


@dataclass
class MergerResult:
    transaction: pd.Series
    sources_uses: pd.DataFrame
    ppa: pd.Series
    pro_forma: pd.DataFrame
    ownership: pd.Series


def run_merger(inp: MergerInputs, **overrides) -> MergerResult:
    deal = replace(inp.deal, **overrides) if overrides else inp.deal
    a, t = inp.acquirer, inp.target
    n = inp.years
    if len(t.net_income) != n:
        raise ValueError("acquirer and target must have the same number of forecast years")
    pct_debt = 1 - deal.pct_stock - deal.pct_cash_on_hand
    if pct_debt < -1e-12:
        raise ValueError("stock + cash consideration exceeds 100%")
    pct_debt = max(pct_debt, 0.0)

    offer_price = t.share_price * (1 + deal.offer_premium)
    equity_purchase_price = offer_price * t.diluted_shares
    enterprise_value = equity_purchase_price + t.net_debt

    stock_consideration = equity_purchase_price * deal.pct_stock
    cash_consideration = equity_purchase_price * deal.pct_cash_on_hand
    debt_consideration = equity_purchase_price * pct_debt
    refinanced = t.net_debt if deal.refinance_target_debt else 0.0
    new_debt_ex_fees = debt_consideration + refinanced + deal.advisory_fees
    financing_fees = new_debt_ex_fees * deal.financing_fee_pct / (1 - deal.financing_fee_pct)
    new_debt = new_debt_ex_fees + financing_fees
    new_shares = stock_consideration / a.share_price
    exchange_ratio = offer_price * deal.pct_stock / a.share_price

    if cash_consideration > a.cash + 1e-9:
        raise ValueError(f"cash used ({cash_consideration:,.0f}) exceeds acquirer cash ({a.cash:,.0f})")

    # purchase price allocation
    excess = equity_purchase_price - t.book_value_of_equity
    intangibles = max(excess, 0.0) * deal.intangibles_pct_of_premium
    dtl = intangibles * deal.tax_rate
    goodwill = excess - intangibles + dtl
    annual_amort = intangibles / deal.intangible_life_years
    ppa = pd.Series({
        "Equity purchase price": equity_purchase_price,
        "Less: target book value of equity": -t.book_value_of_equity,
        "Excess purchase price": excess,
        "Identified intangibles write-up": intangibles,
        "Deferred tax liability on write-up": dtl,
        "Goodwill": goodwill,
        "Annual intangible amortisation (pre-tax)": annual_amort,
    })

    su = pd.DataFrame([
        ("Sources", "Acquirer stock issued", stock_consideration),
        ("Sources", "Acquirer cash on hand", cash_consideration),
        ("Sources", "New acquisition debt", new_debt),
        ("Uses", "Purchase of target equity", equity_purchase_price),
        ("Uses", "Refinance target net debt", refinanced),
        ("Uses", "Advisory & transaction fees", deal.advisory_fees),
        ("Uses", "Financing fees", financing_fees),
    ], columns=["Side", "Item", "Amount"])

    # pro forma P&L per year
    phase = (deal.synergy_phase_in + [deal.synergy_phase_in[-1]] * n)[:n]
    integ = (deal.integration_costs + [0.0] * n)[:n]
    rows = []
    pro_forma_shares = a.diluted_shares + new_shares
    for i in range(n):
        syn = deal.synergies_run_rate * phase[i]
        # Target standalone NI already bears interest on its own net debt, so refinancing it is treated
        # as like-for-like and only the incremental acquisition debt is charged below.
        adj = {
            "Acquirer net income": a.net_income[i],
            "Target net income": t.net_income[i],
            "Synergies (after tax)": syn * (1 - deal.tax_rate),
            "Integration costs (after tax)": -integ[i] * (1 - deal.tax_rate) if deal.include_integration_costs else 0.0,
            "Interest on new debt (after tax)": -(debt_consideration + deal.advisory_fees + financing_fees)
                                                 * deal.cost_of_new_debt * (1 - deal.tax_rate),
            "Forgone interest on cash (after tax)": -cash_consideration * deal.interest_on_cash * (1 - deal.tax_rate),
            "Intangible amortisation (after tax)": -annual_amort * (1 - deal.tax_rate),
            "Financing fee amortisation (after tax)":
                -(financing_fees / deal.financing_fee_amort_years if i < deal.financing_fee_amort_years else 0.0)
                * (1 - deal.tax_rate),
        }
        pf_ni = sum(adj.values())
        pf_eps = pf_ni / pro_forma_shares
        sa_eps = a.eps[i]
        # pre-tax synergies needed to break even on EPS this year
        gap = sa_eps * pro_forma_shares - (pf_ni - adj["Synergies (after tax)"])
        breakeven = max(gap, 0.0) / (1 - deal.tax_rate)
        rows.append({**adj, "Pro forma net income": pf_ni, "Pro forma diluted shares": pro_forma_shares,
                     "Pro forma EPS": pf_eps, "Acquirer standalone EPS": sa_eps,
                     "Accretion / (dilution) $": pf_eps - sa_eps,
                     "Accretion / (dilution) %": pf_eps / sa_eps - 1,
                     "Pre-tax synergies to break even": breakeven})
    pro_forma = pd.DataFrame(rows, index=pd.Index([inp.first_year + i for i in range(n)], name="Year")).T

    pf_ebitda0 = a.ebitda[0] + t.ebitda[0] + deal.synergies_run_rate * phase[0]
    pf_net_debt = a.net_debt + new_debt + cash_consideration - refinanced + t.net_debt
    transaction = pd.Series({
        "Offer price per share": offer_price,
        "Offer premium": deal.offer_premium,
        "Equity purchase price": equity_purchase_price,
        "Enterprise value": enterprise_value,
        "EV / target EBITDA (Y1)": enterprise_value / t.ebitda[0],
        "Offer P/E (Y1)": offer_price / t.eps[0],
        "Acquirer P/E (Y1)": a.pe,
        "Exchange ratio (stock component)": exchange_ratio,
        "New shares issued (m)": new_shares,
        "% stock / cash / debt": f"{deal.pct_stock:.0%} / {deal.pct_cash_on_hand:.0%} / {pct_debt:.0%}",
        "Pro forma net debt": pf_net_debt,
        "Pro forma net debt / EBITDA (Y1)": pf_net_debt / pf_ebitda0,
    })
    ownership = pd.Series({
        f"{a.name} shareholders": a.diluted_shares / pro_forma_shares,
        f"{t.name} shareholders": new_shares / pro_forma_shares,
    })
    return MergerResult(transaction, su, ppa, pro_forma, ownership)


def sensitivity(inp: MergerInputs, row_param: str, row_values: List[float],
                col_param: str, col_values: List[float], year_index: int = 0) -> pd.DataFrame:
    """Accretion / (dilution) % for any two DealTerms fields, e.g. offer_premium x pct_stock."""
    data = []
    for rv in row_values:
        line = []
        for cv in col_values:
            over = {row_param: rv, col_param: cv}
            if "pct_stock" in over and "pct_cash_on_hand" not in over:
                over["pct_cash_on_hand"] = min(inp.deal.pct_cash_on_hand, 1 - over["pct_stock"])
            r = run_merger(inp, **over)
            line.append(r.pro_forma.loc["Accretion / (dilution) %"].iloc[year_index])
        data.append(line)
    return pd.DataFrame(data, index=pd.Index(row_values, name=row_param),
                        columns=pd.Index(col_values, name=col_param))
