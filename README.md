# M&A Merger Model – Accretion / Dilution

A merger model in Python that answers the first question every M&A banker gets from a client
CEO: **"Is this deal accretive to our EPS, and what can we afford to pay?"**

![Accretion / dilution](output/accretion_dilution.png)

## Features

* **Transaction overview** – offer price and premium, equity value, enterprise value, EV/EBITDA
  and P/E paid, exchange ratio, new shares issued, pro forma leverage
* **Flexible consideration mix** – any blend of acquirer stock, balance-sheet cash and new debt,
  with optional refinancing of the target's net debt
* **Purchase price allocation** – intangible write-up, deferred tax liability and goodwill, with
  the incremental amortisation flowing through pro forma earnings
* **Pro forma EPS bridge** – acquirer + target net income, phased synergies, interest on new debt,
  interest forgone on cash, intangible and financing-fee amortisation, integration costs (optional)
* **Accretion / (dilution)** in $ and %, and the **pre-tax synergies needed to break even**
* **Pro forma ownership** split
* **Sensitivities** – any two deal terms (e.g. premium × % stock, synergies × premium)
* Excel workbook with colour-scaled sensitivity tables

## Quick start

```bash
pip install -r requirements.txt
python -m merger examples/project_harbor.json --out output
python -m pytest -q
```

Sample (illustrative): Meridian Foods acquires Coastal Brands at a 30% premium, 50% stock /
15% cash / 35% debt, $180m run-rate synergies phased 40% / 80% / 100%.

```
Year                                        2026      2027      2028
Pro forma EPS                              3.630     4.031     4.373
Acquirer standalone EPS                    3.707     3.963     4.220
Accretion / (dilution) %                  -0.021     0.017     0.036
Pre-tax synergies to break even          118.765   102.579    86.393
```

Dilutive in year one, accretive from year two once synergies ramp – a typical board-deck story.

## Tests

Includes the classic sanity check: in an all-stock deal with no synergies, the transaction is
accretive **if and only if** the acquirer's P/E exceeds the P/E paid for the target. Also
verified: sources = uses, break-even synergies give exactly 0% accretion, goodwill reconciles,
ownership sums to 100%, and invalid financing structures are rejected.

## Layout

```
merger/model.py     engine
merger/excel.py     workbook writer
merger/__main__.py  CLI and charts
examples/           deal inputs (JSON)
tests/              pytest suite
```

Companies and figures are fictitious.
