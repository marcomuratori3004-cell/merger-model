"""CLI: python -m merger examples/project_harbor.json --out output/"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .excel import build_workbook
from .model import MergerInputs, run_merger, sensitivity


def _chart(inp, res, sens, out: Path) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 4.8), gridspec_kw={"width_ratios": [1.1, 1]})
    pf = res.pro_forma
    years = [str(c) for c in pf.columns]
    x = np.arange(len(years))
    ax1.bar(x - 0.18, pf.loc["Acquirer standalone EPS"], 0.36, label="Standalone EPS", color="#8EA9DB")
    ax1.bar(x + 0.18, pf.loc["Pro forma EPS"], 0.36, label="Pro forma EPS", color="#1F3864")
    for i, v in enumerate(pf.loc["Accretion / (dilution) %"]):
        ax1.text(i + 0.18, pf.loc["Pro forma EPS"].iloc[i] * 1.01, f"{v:+.1%}", ha="center", fontsize=9,
                 color="#548235" if v >= 0 else "#C00000", weight="bold")
    ax1.set_xticks(x, years)
    ax1.set_ylim(0, pf.loc[["Acquirer standalone EPS", "Pro forma EPS"]].values.max() * 1.15)
    ax1.legend(frameon=False, loc="upper left")
    ax1.set_title("EPS accretion / (dilution)", fontsize=10)
    ax1.spines[["top", "right"]].set_visible(False)

    im = ax2.imshow(sens.values, cmap="RdYlGn", vmin=-0.05, vmax=0.05, aspect="auto")
    ax2.set_xticks(range(sens.shape[1]), [f"{c:.0%}" for c in sens.columns])
    ax2.set_yticks(range(sens.shape[0]), [f"{r:.0%}" for r in sens.index])
    ax2.set_xlabel("% of consideration in stock")
    ax2.set_ylabel("Offer premium")
    for i in range(sens.shape[0]):
        for j in range(sens.shape[1]):
            ax2.text(j, i, f"{sens.values[i, j]:+.1%}", ha="center", va="center", fontsize=8)
    ax2.set_title("Y1 accretion / (dilution) sensitivity", fontsize=10)
    fig.colorbar(im, ax=ax2, format=lambda v, _: f"{v:.0%}")
    fig.suptitle(f"{inp.acquirer.name} acquisition of {inp.target.name}", fontsize=12, weight="bold")
    fig.tight_layout()
    fig.savefig(out / "accretion_dilution.png", dpi=150)
    plt.close(fig)


def main() -> None:
    p = argparse.ArgumentParser(description="Run an accretion / dilution merger model")
    p.add_argument("inputs")
    p.add_argument("--out", default="output")
    args = p.parse_args()

    inp = MergerInputs.from_json(args.inputs)
    res = run_merger(inp)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    print(f"\n{inp.acquirer.name} / {inp.target.name}\n")
    for k, v in res.transaction.items():
        print(f"  {k:36}{v if isinstance(v, str) else f'{v:,.2f}':>16}")
    print("\nPro forma EPS bridge")
    print(res.pro_forma.to_string(float_format=lambda x: f"{x:,.3f}"))
    print("\nPro forma ownership")
    print(res.ownership.to_string(float_format=lambda x: f"{x:.1%}"))

    prem = [0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45]
    stock = [0.0, 0.25, 0.50, 0.75, 0.85]
    sens = sensitivity(inp, "offer_premium", prem, "pct_stock", stock, year_index=0)
    syn = [0.0, 90.0, 180.0, 270.0, 360.0]
    sens2 = sensitivity(inp, "synergies_run_rate", syn, "offer_premium", [0.20, 0.30, 0.40], year_index=1)
    print("\nY1 accretion / (dilution) – offer premium (rows) x % stock (columns)")
    print(sens.to_string(float_format=lambda x: f"{x:+.1%}"))

    xlsx = build_workbook(inp, res, sens, sens2, out / "merger_model.xlsx")
    _chart(inp, res, sens, out)
    print(f"\nWrote {xlsx} and {out / 'accretion_dilution.png'}")


if __name__ == "__main__":
    main()
