#!/usr/bin/env python3
"""Plots of the sync round 2 histograms written by make_sync_histograms.py.

    <out>/individual/<sample>/<sample>__<region>__<category>__<var>.png   every histogram on its own
    <out>/stack/<region>__<category>__<var>.png                         background stack + signals + Data,
                                                                        with a Data/MC ratio panel
                                                                        (+ _log.png with a log y axis);
                                                                        <category> also Inclusive = ggF + VBF

Usage (cmsenv):
    python3 plot_sync_histograms.py                        # histograms/sync_histograms_2024_<sample>.root
    python3 plot_sync_histograms.py --input "histograms/sync_histograms_2024_test_*.root" --pdf

Blinding: the Data histograms have no events with the BSC mass in 120-130 GeV (make_sync_histograms.py).
In the SR the MC still includes 120-130 GeV, so a Data/MC comparison there is only meaningful for m(mumu):
the SR stack plots show Data for m(mumu) only, with the 120-130 GeV bins masked, and no Data otherwise.
"""

import argparse
import glob
import os
import re
import warnings
warnings.filterwarnings("ignore", message="Data has no positive values")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mplhep as hep
import numpy as np
import uproot

HERE = os.path.dirname(os.path.abspath(__file__))

# ----------------------------------------------------------------------------------------------------
# Configuration
# ----------------------------------------------------------------------------------------------------
BACKGROUNDS = ["TTbar", "EWKZ", "DY"]   # stacked, bottom to top
SIGNALS = ["ggH", "VBF"]                # drawn as lines on top of the stack
SIGNAL_SCALE = 100                      # signals are multiplied by this in the stack plots
DATA = "Data"
COLORS = {"DY": "#5790fc", "EWKZ": "#f89c20", "TTbar": "#964a8b",
          "ggH": "#e42536", "VBF": "#2ca02c", "Data": "black"}
LABELS = {"DY": "DY", "EWKZ": "EWK Z", "TTbar": r"$t\bar{t}$", "ggH": "ggH", "VBF": "VBF", "Data": "Data"}
BLIND_WINDOW = (120.0, 130.0)           # Data bins in this m(mumu) range are never drawn
MASS_VAR = "mll"
INCLUSIVE = "Inclusive"                 # extra stack-plot category: the sum of these (exclusive) categories
INCLUSIVE_FROM = ["ggF", "VBF"]
LUMI = {"2024": 109.95}                 # fb^-1, lib/Run3Constants.h
# ----------------------------------------------------------------------------------------------------

NAME = re.compile(r"^(?P<sample>.+?)__(?P<region>.+?)__(?P<category>.+?)__(?P<var>.+)$")


def read(paths):
    hists = {}
    for path in paths:
        hists.update(read_file(path))
    return hists


def read_file(path):
    hists = {}
    with uproot.open(path) as f:
        for key in f.keys(cycle=False):
            m = NAME.match(key)
            if not m:
                continue
            h = f[key]
            title = h.member("fXaxis").member("fTitle") or m["var"]
            hists[(m["sample"], m["region"], m["category"], m["var"])] = {
                "values": h.values(), "errors": h.errors(), "edges": h.axis().edges(), "xlabel": title}
    return hists


def add_inclusive(hists):
    """Adds the INCLUSIVE category (stack plots only): the sum of the categories in INCLUSIVE_FROM.
    ggF and VBF are exclusive (CreateTuple isggHCategory / isVBFCategory), so this is their union."""
    out = dict(hists)
    for (sample, region, category, var) in hists:
        if category != INCLUSIVE_FROM[0]:
            continue
        parts = [hists.get((sample, region, c, var)) for c in INCLUSIVE_FROM]
        if any(p is None for p in parts):
            continue
        out[(sample, region, INCLUSIVE, var)] = {
            "values": sum(p["values"] for p in parts),
            "errors": np.sqrt(sum(p["errors"] ** 2 for p in parts)),
            "edges": parts[0]["edges"], "xlabel": parts[0]["xlabel"]}
    return out


def blind_mask(edges, var):
    """True for the bins that overlap the blinded window (only for the mass variable)."""
    if var != MASS_VAR:
        return np.zeros(len(edges) - 1, dtype=bool)
    return (edges[1:] > BLIND_WINDOW[0]) & (edges[:-1] < BLIND_WINDOW[1])


def label(ax, era, text):
    hep.cms.label(ax=ax, data=True, label="Preliminary", year=era, lumi=LUMI.get(era), com=13.6, fontsize=14)
    ax.text(0.03, 0.95, text, transform=ax.transAxes, va="top", fontsize=12)
    ax.yaxis.get_offset_text().set_x(-0.1)  # keep the x10^n label clear of the CMS label


def save(fig, path, pdf):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, dpi=110, bbox_inches="tight")
    if pdf:
        fig.savefig(path.replace(".png", ".pdf"), bbox_inches="tight")
    plt.close(fig)


def plot_individual(h, key, era, out, pdf):
    sample, region, category, var = key
    values, errors, edges = h["values"].copy(), h["errors"].copy(), h["edges"]
    fig, ax = plt.subplots(figsize=(7, 6))
    if sample == DATA:
        mask = blind_mask(edges, var)
        values[mask], errors[mask] = np.nan, np.nan
        centers = 0.5 * (edges[1:] + edges[:-1])
        ax.errorbar(centers, values, yerr=errors, fmt="o", ms=3, color="black",
                    label=f"{LABELS[sample]} ({np.nansum(values):.0f})")
    else:
        hep.histplot(values, edges, yerr=errors, ax=ax, histtype="step", color=COLORS.get(sample),
                     label=f"{LABELS.get(sample, sample)} ({values.sum():.4g})")
    ax.set_xlim(edges[0], edges[-1])
    ax.set_ylim(bottom=0)
    ax.set_xlabel(h["xlabel"])
    ax.set_ylabel("Events / bin")
    ax.legend(loc="upper right", fontsize=11)
    label(ax, era, f"{region}, {category}")
    save(fig, os.path.join(out, "individual", sample, f"{sample}__{region}__{category}__{var}.png"), pdf)


def plot_stack(hists, region, category, var, era, out, pdf, log):
    get = lambda s: hists.get((s, region, category, var))
    backgrounds = [s for s in BACKGROUNDS if get(s) is not None]
    if not backgrounds:
        return
    edges = get(backgrounds[0])["edges"]
    xlabel = get(backgrounds[0])["xlabel"]
    centers = 0.5 * (edges[1:] + edges[:-1])
    mc = sum(get(s)["values"] for s in backgrounds)
    mc_err = np.sqrt(sum(get(s)["errors"] ** 2 for s in backgrounds))

    # Data: only where it is comparable to the MC (see the docstring)
    data = get(DATA)
    show_data = data is not None and (region != "SR" or var == MASS_VAR)
    fig, (ax, rax) = plt.subplots(2, 1, figsize=(7, 7.5), sharex=True,
                                  gridspec_kw={"height_ratios": [3, 1], "hspace": 0.05})
    hep.histplot([get(s)["values"] for s in backgrounds], edges, ax=ax, stack=True, histtype="fill",
                 color=[COLORS[s] for s in backgrounds],
                 label=[f"{LABELS[s]} ({get(s)['values'].sum():.4g})" for s in backgrounds])
    ax.stairs(mc + mc_err, edges, baseline=mc - mc_err, fill=True, color="none", hatch="////",
              edgecolor="gray", linewidth=0, label="MC stat. unc.")
    for s in SIGNALS:
        if get(s) is not None:
            hep.histplot(get(s)["values"] * SIGNAL_SCALE, edges, ax=ax, histtype="step", color=COLORS[s],
                         linewidth=2, label=f"{LABELS[s]} x{SIGNAL_SCALE} ({get(s)['values'].sum():.3g})")
    if show_data:
        values, errors = data["values"].copy(), data["errors"].copy()
        mask = blind_mask(edges, var)
        values[mask], errors[mask] = np.nan, np.nan
        ax.errorbar(centers, values, yerr=errors, fmt="o", ms=3, color="black",
                    label=f"Data ({np.nansum(values):.0f})")
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = np.where(mc > 0, values / mc, np.nan)
            ratio_err = np.where(mc > 0, errors / mc, np.nan)
        rax.errorbar(centers, ratio, yerr=ratio_err, fmt="o", ms=3, color="black")
    elif data is not None:
        ax.text(0.03, 0.88, "Data blinded", transform=ax.transAxes, va="top", fontsize=11)
    with np.errstate(divide="ignore", invalid="ignore"):
        rel = np.where(mc > 0, mc_err / mc, 0.)
    rax.stairs(1 + rel, edges, baseline=1 - rel, fill=True, color="lightgray")
    rax.axhline(1, color="gray", linestyle="--", linewidth=1)
    if show_data and BLIND_WINDOW and var == MASS_VAR:
        for a in (ax, rax):
            a.axvspan(*BLIND_WINDOW, color="gray", alpha=0.15, linewidth=0)

    ax.set_xlim(edges[0], edges[-1])
    top = max(np.nanmax(mc + mc_err), np.nanmax(data["values"]) if show_data else 0)
    if log:
        positive = mc[mc > 0]
        ax.set_yscale("log")
        ax.set_ylim(max(positive.min() * 0.5, 1e-3) if positive.size else 1e-3, top * 100 if top > 0 else 1)
    else:
        ax.set_ylim(0, top * 1.5 if top > 0 else 1)
    ax.set_ylabel("Events / bin")
    ax.legend(loc="upper right", fontsize=10, ncol=2)
    label(ax, era, f"{region}, {category}")
    rax.set_ylim(0.5, 1.5)
    rax.set_ylabel("Data / MC")
    rax.set_xlabel(xlabel)
    suffix = "_log" if log else ""
    save(fig, os.path.join(out, "stack", f"{region}__{category}__{var}{suffix}.png"), pdf)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", nargs="+", default=[os.path.join(HERE, "histograms", "sync_histograms_2024_*.root")],
                        help="per-process ROOT files (glob patterns allowed)")
    parser.add_argument("--out", help="default: <input directory>/plots")
    parser.add_argument("--era", default="2024")
    parser.add_argument("--pdf", action="store_true", help="also write PDFs")
    parser.add_argument("--no-individual", action="store_true", help="only the stack plots")
    args = parser.parse_args()
    inputs = sorted(f for pattern in args.input for f in glob.glob(pattern))
    if not inputs:
        raise SystemExit(f"No input files match {args.input}")
    out = args.out or os.path.join(os.path.dirname(os.path.abspath(inputs[0])), "plots")

    plt.style.use(hep.style.CMS)
    hists = read(inputs)
    print(f"{len(hists)} histograms in " + ", ".join(os.path.basename(f) for f in inputs))

    if not args.no_individual:
        for key, h in hists.items():
            plot_individual(h, key, args.era, out, args.pdf)
    hists = add_inclusive(hists)
    combos = sorted({(r, c, v) for (_, r, c, v) in hists})
    for region, category, var in combos:
        for log in (False, True):
            plot_stack(hists, region, category, var, args.era, out, args.pdf, log)
    n_ind = 0 if args.no_individual else len(hists)
    print(f"Wrote {n_ind} individual plots and {2 * len(combos)} stack plots to {out}")


if __name__ == "__main__":
    main()
