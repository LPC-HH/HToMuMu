"""Validation of the DY Z pT (qT) reweighting (lib/ZptReweight.h, data/theory/README.md).

Every CreateTuple output of the stitched DY carries both the reweighted `weight` and the nominal `weight_no_zpt`,
plus `zpt_weight`, `gen_Vpt` and `gen_Vmass`, so each plot is the same events filled twice.

Checks
  0. theory  : gen qT in pb/GeV per region: the DYTurbo spectrum implied by the JSON (nominal MC x raw JSON ratio, no
               cap, clip or norm) vs the nominal and the reweighted DY. The JSON holds only the DYTurbo/MC ratio, not
               an absolute prediction, so "theory" here is MC x ratio.
  1. closure : gen_Vpt with weight / weight_no_zpt, per mass region (ZR 70-106, SB 106-160 GeV); the ratio must
               reproduce the DYTurbo/MC JSON ratio (capped at qT = 50 GeV, clipped to [0.01, 1.5]) x stitch_zpt_norm
  2. norm    : sum of weights per gen region and in gen 105-160 GeV, with and without the reweighting (the inclusive
               DY per region is unchanged by construction; the stitched 105-160 should move by < ~0.5%)
  3. reco    : diMuon_pt / diMuon_mass, reweighted vs nominal, in the Z peak and 110-150 GeV
  4. data    : (optional, --data) Data/MC reco diMuon_pt, Z peak and the 110-120 + 130-150 GeV sidebands. Data with
               diMuon_bsConstrainedMass (the only mass used to select regions) in 120-130 GeV is dropped on load,
               before anything is computed.
  5. handoff : GenBosonPt switches from the last-copy Z pT to the dressed lepton-pair qT where Pythia writes no Z
               (mostly above ~128 GeV, inside the Higgs window). Mean/median gen qT, fraction with qT < 1 GeV and mean
               zpt_weight vs gen mass (1 GeV bins, 100-160), each with a quadratic fit outside 120-135 GeV extrapolated
               into it (max pull / relative deviation in summary.json), plus the reweighted/nominal reco mass ratio in
               110-150 GeV on a +-2% axis. DY MC only.

Usage (from plot_macros/): set the era and the file locations in the configuration block below, then
  python3 plot_zpt_reweighting.py
"""

from __future__ import annotations

import functools
import json
import os
from pathlib import Path

import awkward as ak
import correctionlib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import mplhep as hep  # noqa: E402
import numpy as np  # noqa: E402
import uproot as ur  # noqa: E402

from utils import fsr_validation as fv  # noqa: E402
from utils.helper import get_canvas, save_figure  # noqa: E402

# ============================================ configuration: edit here ============================================ #
ERA = "2024"
# Tuples written by condor/create_ctuples_jobs_LPC.py: <EOS area>/analyzer_HiggsMuMu_<ANALYZER>/tuples_<TUPLES>/<dataset>/
TUPLE_DIR = "/eos/uscms/store/user/" + os.getenv("USER", "") + "/analyzer_HiggsMuMu_v2.9test2/tuples_v2.9test2.0"
# The stitched DY: all of J0-J2, 105-160 and the VBFFilter (and their extensions when they were processed)
DY_DATASETS = [
    "DYto2Mu-2Jets_0J_Summer24",
    "DYto2Mu-2Jets_1J_Summer24",
    "DYto2Mu-2Jets_2J_Summer24",
    "DYto2Mu-2Jets_105to160_Summer24",
    "DYto2Mu-2Jets_105to160_VBFFilter_Summer24",
]
# Data for the Data/MC shape plots; [] to skip them. Blinded on load (see BLIND_WINDOW)
DATA_DATASETS = [f"Muon{i}_2024{run}" for i in (0, 1) for run in ("C", "D", "E", "F", "G", "H", "I_v1", "I_v2")]
DY_FILES = [f"{TUPLE_DIR}/{ds}/*_tuples.root" for ds in DY_DATASETS]
DATA_FILES = [f"{TUPLE_DIR}/{ds}/*_tuples.root" for ds in DATA_DATASETS]
OUTDIR = None      # None -> plots/zpt_reweighting/<ERA>/
MAX_EVENTS = None  # per sample, None for all
# Integrated luminosity in fb^-1, as lib/Run3Constants.h LUMINOSITY (2025 includes 2026, as in CreateTuple)
LUMI_FB = {"2022": 7.9804, "2022EE": 26.6717, "2023": 17.96, "2023BPix": 9.68, "2024": 109.95,
           "2025": 110.63 + 25.84}
# ================================================================================================================== #

SCRIPT_DIR = Path(__file__).resolve().parent
THEORY_DIR = SCRIPT_DIR / "../data/theory"
PLOT_DIR = SCRIPT_DIR / "../plots/zpt_reweighting"
TREE_NAME = "tree_output"

# As in lib/ZptReweight.h
REGIONS = {"ZR": (70.0, 106.0), "SB": (106.0, 160.0)}
QT_CAP = 50.0
W_MIN, W_MAX = 0.01, 1.5

# Blinding (CLAUDE.md): Data with the BS-constrained (FSR-recovered) mass in [120, 130] GeV is never loaded. It is the
# only mass this macro selects on, so Data and MC go through the same selection.
BLIND_WINDOW = (120.0, 130.0)
BLIND_MASSES = ["diMuon_bsConstrainedMass"]

MC_BRANCHES = ["weight", "weight_no_zpt", "zpt_weight", "gen_Vpt", "gen_Vmass", "diMuon_pt",
               "diMuon_bsConstrainedMass"]
DATA_BRANCHES = ["diMuon_pt"] + BLIND_MASSES

QT_EDGES = np.concatenate([np.arange(0, 50, 2.0), np.arange(50, 100, 5.0), np.arange(100, 201, 20.0)])
QT_LOG_EDGES = np.geomspace(0.1, 200.0, 51)  # theory_vs_mc (log x); qT < 0.1 GeV is not drawn
RECO_PT_EDGES = np.concatenate([np.arange(0, 60, 2.0), np.arange(60, 120, 5.0), np.arange(120, 201, 20.0)])
RECO_REGIONS = {"Zpeak": (70.0, 110.0), "110to150": (110.0, 150.0)}
DATA_REGIONS = {"Zpeak": [(70.0, 110.0)], "sidebands": [(110.0, 120.0), (130.0, 150.0)]}

STYLE_NOM = {"color": "tab:blue", "label": "DY, nominal (weight_no_zpt)"}
STYLE_RW = {"color": "tab:red", "label": "DY, Z pT reweighted (weight)"}
STYLE_DATA = {"color": "black", "label": "Data"}
STYLE_TH = {"color": "black", "label": "DYTurbo (nominal MC x JSON ratio)"}


def load(files, branches, blind, max_events=None):
    arrays, n_read = [], 0
    for path in files:
        with ur.open(path) as f:
            tree = f[TREE_NAME]
            missing = [b for b in branches if b not in tree.keys()]
            if missing:
                raise KeyError(f"{path} is missing {missing}: produce it with the Z pT reweighting CreateTuple")
            stop = None if max_events is None else max_events - n_read
            if stop is not None and stop <= 0:
                break
            arr = tree.arrays(branches, entry_stop=stop)
            if blind:
                # Hard blinding mask, applied before anything else; there is no option to disable it
                inside = np.zeros(len(arr), bool)
                for mass in BLIND_MASSES:
                    m = ak.to_numpy(arr[mass])
                    inside |= (m >= BLIND_WINDOW[0]) & (m <= BLIND_WINDOW[1])
                arr = arr[~inside]
            arrays.append(arr)
            n_read += len(arr)
    events = ak.concatenate(arrays) if len(arrays) > 1 else arrays[0]
    if blind:
        for mass in BLIND_MASSES:
            m = ak.to_numpy(events[mass])
            assert not np.any((m >= BLIND_WINDOW[0]) & (m <= BLIND_WINDOW[1]))
    return {b: ak.to_numpy(events[b]).astype(float) for b in branches}


def region_mask(gen_mass, region):
    lo, hi = REGIONS[region]
    return (gen_mass > lo) & (gen_mass <= hi) if region == "ZR" else (gen_mass > lo) & (gen_mass < hi)


@functools.lru_cache(maxsize=None)
def _correction(region):
    return correctionlib.CorrectionSet.from_file(str(THEORY_DIR / f"qt_norm_reweight_{region}.json"))["qt_norm_reweight"]


def json_ratio_raw(region, qt):
    """The DYTurbo/MC ratio as stored in the JSON: no qT cap and no clip."""
    return _correction(region).evaluate(np.asarray(qt, float))


def json_ratio(region, qt):
    w = _correction(region).evaluate(np.minimum(qt, QT_CAP))
    return np.where((w > W_MAX) | (w < W_MIN), 1.0, w)


# ------------------------------------------------------------------------------------------------------------- #
def closure(dy, region, era, outdir, summary):
    sel = region_mask(dy["gen_Vmass"], region)
    qt = dy["gen_Vpt"][sel]
    w_nom, w_rw, zpt = dy["weight_no_zpt"][sel], dy["weight"][sel], dy["zpt_weight"][sel]
    raw = json_ratio(region, qt)
    # stitch_zpt_norm[region] recovered from the tuples: zpt_weight = raw x norm for every event of the region
    norm = np.median(zpt / raw) if len(zpt) else np.nan
    max_dev = float(np.max(np.abs(zpt / raw / norm - 1))) if len(zpt) else np.nan
    summary[f"{region}_stitch_zpt_norm"] = float(norm)
    summary[f"{region}_max_rel_dev_zpt_weight_vs_json"] = max_dev

    plt.style.use(hep.style.CMS)
    fig, (ax, rax) = get_canvas(draw_ratio=True)
    h_nom, e_nom = fv.whist(qt, w_nom, QT_EDGES)
    h_rw, e_rw = fv.whist(qt, w_rw, QT_EDGES)
    widths = np.diff(QT_EDGES)
    h_nom, e_nom, h_rw, e_rw = h_nom / widths, e_nom / widths, h_rw / widths, e_rw / widths
    hep.histplot(h_nom, QT_EDGES, yerr=e_nom, ax=ax, histtype="step", lw=1.6, **STYLE_NOM)
    hep.histplot(h_rw, QT_EDGES, yerr=e_rw, ax=ax, histtype="step", lw=1.6, **STYLE_RW)
    centers = 0.5 * (QT_EDGES[1:] + QT_EDGES[:-1])
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where(h_nom != 0, h_rw / h_nom, np.nan)
    rax.plot(centers, r, "o", ms=4, color="tab:red", label="reweighted / nominal")
    grid = np.linspace(0.25, QT_EDGES[-1], 800)
    rax.plot(grid, json_ratio(region, grid) * norm, color="black", lw=1.3,
             label=rf"JSON (cap {QT_CAP:.0f} GeV) $\times$ norm {norm:.4f}")
    rax.axhline(1, color="gray", ls="--", lw=1)
    rax.set_ylim(0.6, 1.4)
    rax.set_ylabel("Ratio", fontsize=16)
    rax.set_xlabel(r"gen $q_T$ [GeV]")
    rax.legend(fontsize=11, loc="upper right", ncol=2, frameon=False)
    ax.set_yscale("log")
    ax.set_ylabel("Events / GeV")
    ax.set_xlim(QT_EDGES[0], QT_EDGES[-1])
    rax.set_xlim(QT_EDGES[0], QT_EDGES[-1])
    ax.tick_params(labelbottom=False)
    lo, hi = REGIONS[region]
    ax.text(0.04, 0.95, f"{region}: {lo:.0f} < gen $m_{{\\ell\\ell}}$ < {hi:.0f} GeV", transform=ax.transAxes,
            va="top", fontsize=16)
    ax.legend(fontsize=14, loc="upper right")
    fv.cms_label(ax, era, False)
    save_figure(fig, outdir, f"closure_gen_qT_{region}")
    plt.close(fig)

    # zpt_weight distribution
    fig, ax = plt.subplots(figsize=(9, 7))
    ax.hist(zpt, bins=np.linspace(0.5, 1.6, 111), weights=np.abs(w_nom), histtype="step", color="tab:red", lw=1.6)
    ax.set_xlabel("zpt_weight")
    ax.set_ylabel("|weight_no_zpt| / bin")
    ax.set_yscale("log")
    ax.text(0.04, 0.95, region, transform=ax.transAxes, va="top", fontsize=16)
    fv.cms_label(ax, era, False)
    save_figure(fig, outdir, f"zpt_weight_{region}")
    plt.close(fig)


def theory_vs_mc(dy, region, era, outdir, summary):
    """gen qT in pb/GeV: DYTurbo (nominal x raw JSON ratio) vs the nominal and the reweighted DY, ratios to theory."""
    sel = region_mask(dy["gen_Vmass"], region)
    qt = dy["gen_Vpt"][sel]
    w_nom, w_rw = dy["weight_no_zpt"][sel], dy["weight"][sel]
    w_th = w_nom * json_ratio_raw(region, qt)
    # weight = lumi [fb^-1] x XS [pb] x 1000 / sum(genWeight) x ... (lib/Utils.h), so pb = weight / (lumi x 1000)
    to_pb_per_gev = 1.0 / (LUMI_FB[era] * 1000.0) / np.diff(QT_LOG_EDGES)
    hists = {}
    for name, w in (("theory", w_th), ("nominal", w_nom), ("reweighted", w_rw)):
        h, e = fv.whist(qt, w, QT_LOG_EDGES)
        hists[name] = (h * to_pb_per_gev, e * to_pb_per_gev)
        summary[f"{region}_xsec_pb_{name}"] = float(w.sum() / (LUMI_FB[era] * 1000.0))

    plt.style.use(hep.style.CMS)
    fig, (ax, rax) = get_canvas(draw_ratio=True)
    for name, style in (("theory", STYLE_TH), ("nominal", STYLE_NOM), ("reweighted", STYLE_RW)):
        h, e = hists[name]
        hep.histplot(h, QT_LOG_EDGES, yerr=e, ax=ax, histtype="step", lw=2.0 if name == "theory" else 1.6, **style)
    centers = np.sqrt(QT_LOG_EDGES[1:] * QT_LOG_EDGES[:-1])
    h_th = hists["theory"][0]
    for name, color, label in (("nominal", "tab:blue", "nominal / theory"),
                               ("reweighted", "tab:red", "reweighted / theory")):
        with np.errstate(divide="ignore", invalid="ignore"):
            r = np.where(h_th != 0, hists[name][0] / h_th, np.nan)
        rax.plot(centers, r, "o", ms=4, color=color, label=label)
    norm = summary.get(f"{region}_stitch_zpt_norm", np.nan)
    rax.axhline(1, color="gray", ls="--", lw=1)
    if np.isfinite(norm):
        rax.axhline(norm, color="tab:red", ls=":", lw=1.2, label=f"norm {norm:.4f}")
    rax.axvline(QT_CAP, color="gray", ls=":", lw=1)
    rax.set_ylim(0.5, 1.6)
    rax.set_ylabel("MC / theory", fontsize=16)
    rax.set_xlabel(r"gen $q_T$ [GeV]")
    rax.legend(fontsize=11, loc="upper left", ncol=3, frameon=False)
    ax.set_xscale("log")
    rax.set_xscale("log")
    ax.set_yscale("log")
    # headroom (log y) so the spectrum stays below the legend and the region label
    pos = np.concatenate([h[h > 0] for h, _ in hists.values()])
    if len(pos):
        ax.set_ylim(0.5 * pos.min(), 40 * pos.max())
    ax.set_ylabel(r"d$\sigma$/d$q_T$ [pb/GeV]")
    ax.set_xlim(QT_LOG_EDGES[0], QT_LOG_EDGES[-1])
    rax.set_xlim(QT_LOG_EDGES[0], QT_LOG_EDGES[-1])
    ax.tick_params(labelbottom=False)
    lo, hi = REGIONS[region]
    ax.text(0.04, 0.95, f"{region}: {lo:.0f} < gen $m_{{\\ell\\ell}}$ < {hi:.0f} GeV\nafter event selection",
            transform=ax.transAxes, va="top", fontsize=16)
    ax.legend(fontsize=14, loc="upper right")
    fv.cms_label(ax, era, False)
    save_figure(fig, outdir, f"theory_vs_mc_qT_{region}")
    plt.close(fig)


def normalisation(dy, summary):
    masks = {region: region_mask(dy["gen_Vmass"], region) for region in REGIONS}
    masks["other"] = ~(masks["ZR"] | masks["SB"])
    masks["gen_105to160"] = (dy["gen_Vmass"] > 105) & (dy["gen_Vmass"] < 160)
    print("\nSum of weights after selection (stitched DY), nominal -> reweighted:")
    for name, m in masks.items():
        s_nom, s_rw = dy["weight_no_zpt"][m].sum(), dy["weight"][m].sum()
        change = s_rw / s_nom - 1 if s_nom else np.nan
        summary[f"sumw_{name}"] = {"nominal": float(s_nom), "reweighted": float(s_rw), "rel_change": float(change)}
        print(f"  {name:<13} {s_nom:14.2f} -> {s_rw:14.2f}  ({100 * change:+.3f}%)")
    other_not_one = int(np.sum(masks["other"] & (dy["zpt_weight"] != 1)))
    summary["n_other_region_with_zpt_weight_not_1"] = other_not_one
    print("  events outside 70-160 GeV with zpt_weight != 1 (expect 0):", other_not_one)
    print("  NOTE: only the pre-selection sums are conserved by construction; the post-selection change reflects the"
          " qT dependence of the acceptance.")


def reco(dy, era, outdir):
    mass = dy["diMuon_bsConstrainedMass"]
    for name, (lo, hi) in RECO_REGIONS.items():
        sel = (mass > lo) & (mass < hi)
        series = [(dy["diMuon_pt"][sel], dy["weight_no_zpt"][sel], STYLE_NOM, False),
                  (dy["diMuon_pt"][sel], dy["weight"][sel], STYLE_RW, False)]
        fv.overlay(series, RECO_PT_EDGES, r"$p_T^{\mu\mu}$ [GeV]", outdir, f"reco_diMuon_pt_{name}", era,
                   title=f"{lo:.0f} < $m_{{\\mu\\mu}}$ < {hi:.0f} GeV", density=False,
                   ratio_label="rw / nom", logy=True, per_gev=True)  # variable bin widths
    edges = np.arange(70, 150.5, 1.0)
    series = [(mass, dy["weight_no_zpt"], STYLE_NOM, False), (mass, dy["weight"], STYLE_RW, False)]
    fv.overlay(series, edges, r"$m_{\mu\mu}$ [GeV]", outdir, "reco_diMuon_mass", era, density=False,
               ratio_label="rw / nom", logy=True)


# 5. GenBosonPt handoff. gen_Vpt is the last-copy Z pT when Pythia wrote a Z (mostly below ~128 GeV) and otherwise the
# dressed (dR < 0.1) hard-process lepton pair qT (src/HmmAnalyzer.cc GenBosonPt). The share of the second definition
# grows across the Higgs window, so a mismatch between the two shows up as a step in these profiles vs gen mass. The
# tuples have no per-event flag for which definition was used, so this test is indirect.
HANDOFF_EDGES = np.arange(100.0, 160.5, 1.0)  # gen_Vmass bins
HANDOFF_WINDOW = (120.0, 135.0)  # where the handoff happens; excluded from the smooth reference fit
HANDOFF_EXPECTED = 128.0  # approximate mass above which Pythia stops writing the Z
HANDOFF_LOW_QT = 1.0  # GeV: a fallback that lost the ISR recoil would give qT ~ 0
RECO_RATIO_EDGES = np.arange(110.0, 150.5, 1.0)


def _binned_stats(x, values, w, edges):
    """Per bin of x: weighted mean of values and its error, and the |w|-weighted median (negative aMC@NLO weights make
    a signed-weight median ill-defined)."""
    idx = np.digitize(x, edges) - 1
    n = len(edges) - 1
    mean, err, median = np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan)
    for i in range(n):
        sel = idx == i
        sw = w[sel].sum()
        if sel.sum() < 2 or sw == 0:
            continue
        v, wi = values[sel], w[sel]
        mean[i] = np.sum(wi * v) / sw
        err[i] = np.sqrt(np.sum(wi**2 * (v - mean[i]) ** 2)) / abs(sw)
        order = np.argsort(v)
        cum = np.cumsum(np.abs(wi[order]))
        median[i] = v[order][np.searchsorted(cum, 0.5 * cum[-1])]
    return mean, err, median


def _step_test(centers, y, err):
    """Quadratic fit to the bins outside HANDOFF_WINDOW (within the SB region), extrapolated into it. Returns the max |pull|,
    the max relative and the max absolute deviation of the bins inside the window, and the fitted curve."""
    lo, hi = HANDOFF_WINDOW
    ok = np.isfinite(y) & np.isfinite(err) & (err > 0)
    in_sb = centers > REGIONS["SB"][0]
    ref = ok & in_sb & ((centers < lo) | (centers > hi))
    win = ok & (centers > lo) & (centers < hi)
    if ref.sum() < 4 or win.sum() == 0:
        return np.nan, np.nan, np.nan, None
    coef = np.polyfit(centers[ref], y[ref], 2, w=1.0 / err[ref])
    fit = np.polyval(coef, centers)
    pulls = (y[win] - fit[win]) / err[win]
    dev = y[win] - fit[win]
    return float(np.max(np.abs(pulls))), float(np.max(np.abs(dev / fit[win]))), float(np.max(np.abs(dev))), fit


def _profile_plot(centers, series, ylabel, name, era, outdir, summary, fit_on=None, absolute=False, ylim=None,
                  xlabel=r"gen $m_{\ell\ell}$ [GeV]"):
    """absolute: quote the absolute deviation from the fit (for small fractions, where a relative one is meaningless)"""
    plt.style.use(hep.style.CMS)
    fig, ax = plt.subplots(figsize=(10, 8))
    for y, err, style in series:
        ax.errorbar(centers, y, yerr=err, fmt="o", ms=4, capsize=0, **style)
    if fit_on is not None:
        y, err, _ = series[fit_on]
        max_pull, max_rel, max_abs, fit = _step_test(centers, y, err)
        summary[f"handoff_{name}"] = {"max_abs_pull_in_window": max_pull, "max_rel_dev_in_window": max_rel,
                                      "max_abs_dev_in_window": max_abs}
        if fit is not None:
            sb = centers > REGIONS["SB"][0]
            ax.plot(centers[sb], fit[sb], color="gray", lw=1.2,
                    label=f"quadratic fit outside {HANDOFF_WINDOW[0]:.0f}-{HANDOFF_WINDOW[1]:.0f} GeV")
            dev_text = f"max |dev.| = {max_abs:.4f}" if absolute else f"max |rel. dev.| = {100 * max_rel:.2f}%"
            ax.text(0.04, 0.06, f"in window: max |pull| = {max_pull:.1f}, {dev_text}", transform=ax.transAxes,
                    fontsize=14)
    ax.axvspan(*HANDOFF_WINDOW, color="gold", alpha=0.15, label="handoff window")
    ax.axvline(HANDOFF_EXPECTED, color="gold", ls="--", lw=1.2)
    if centers[0] < REGIONS["SB"][0]:
        ax.axvline(REGIONS["SB"][0], color="gray", ls=":", lw=1.2, label="ZR / SB boundary (weights change by design)")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_xlim(centers[0] - 0.5, centers[-1] + 0.5)
    if ylim is not None:
        ax.set_ylim(*ylim)
    ax.legend(fontsize=12, loc="upper right", frameon=False)
    fv.cms_label(ax, era, False)
    save_figure(fig, outdir, f"handoff_{name}")
    plt.close(fig)


def handoff(dy, era, outdir, summary):
    m, qt = dy["gen_Vmass"], dy["gen_Vpt"]
    w_nom = dy["weight_no_zpt"]
    centers = 0.5 * (HANDOFF_EDGES[1:] + HANDOFF_EDGES[:-1])

    # 1. mean and median gen qT (nominal weights): should vary smoothly with mass
    mean_qt, err_qt, med_qt = _binned_stats(m, qt, w_nom, HANDOFF_EDGES)
    _profile_plot(centers, [(mean_qt, err_qt, {"color": "tab:blue", "label": "mean gen $q_T$"}),
                            (med_qt, None, {"color": "tab:green", "label": "median gen $q_T$ (|w|)"})],
                  r"gen $q_T$ [GeV]", "gen_qT_vs_mass", era, outdir, summary, fit_on=0)

    # 2. fraction of events with qT ~ 0 (a fallback that kept the LHE qT of a Born event)
    low, err_low, _ = _binned_stats(m, (qt < HANDOFF_LOW_QT).astype(float), w_nom, HANDOFF_EDGES)
    _profile_plot(centers, [(low, err_low, {"color": "tab:purple",
                                            "label": f"fraction gen $q_T$ < {HANDOFF_LOW_QT:.0f} GeV"})],
                  "weighted fraction", "low_qT_fraction_vs_mass", era, outdir, summary, fit_on=0, absolute=True)

    # 3. mean zpt_weight: what the background shape actually receives
    mean_w, err_w, _ = _binned_stats(m, dy["zpt_weight"], w_nom, HANDOFF_EDGES)
    _profile_plot(centers, [(mean_w, err_w, {"color": "tab:red", "label": "mean zpt_weight"})],
                  "mean zpt_weight", "zpt_weight_vs_mass", era, outdir, summary, fit_on=0)

    # 4. reweighted / nominal reco mass, 110-150 GeV, zoomed: does a step survive to the fitted variable?
    mass = dy["diMuon_bsConstrainedMass"]
    h_nom, _ = fv.whist(mass, w_nom, RECO_RATIO_EDGES)
    h_rw, _ = fv.whist(mass, dy["weight"], RECO_RATIO_EDGES)
    # error of the ratio from the per-event spread of zpt_weight (both histograms are the same events)
    _, err_ratio, _ = _binned_stats(mass, dy["zpt_weight"], w_nom, RECO_RATIO_EDGES)
    rc = 0.5 * (RECO_RATIO_EDGES[1:] + RECO_RATIO_EDGES[:-1])
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.where(h_nom != 0, h_rw / h_nom, np.nan)
    # Only the pre-selection sums are conserved by construction, so the ratio after selection is not 1 (qT-dependent
    # acceptance): look for a step, on a +-2% axis around its median
    centre = float(np.nanmedian(ratio))
    _profile_plot(rc, [(ratio, err_ratio, {"color": "tab:red", "label": "reweighted / nominal"})],
                  "reweighted / nominal", "reco_mass_ratio", era, outdir, summary, fit_on=0,
                  ylim=(centre - 0.02, centre + 0.02), xlabel=r"reco $m_{\mu\mu}$ (BS-constrained) [GeV]")


def data_mc(dy, data, era, outdir):
    for name, windows in DATA_REGIONS.items():
        in_mc = np.zeros(len(dy["diMuon_pt"]), bool)
        in_data = np.zeros(len(data["diMuon_pt"]), bool)
        for lo, hi in windows:
            in_mc |= (dy["diMuon_bsConstrainedMass"] > lo) & (dy["diMuon_bsConstrainedMass"] < hi)
            in_data |= (data["diMuon_bsConstrainedMass"] > lo) & (data["diMuon_bsConstrainedMass"] < hi)
        series = [(data["diMuon_pt"][in_data], np.ones(in_data.sum()), STYLE_DATA, True),
                  (dy["diMuon_pt"][in_mc], dy["weight_no_zpt"][in_mc], STYLE_NOM, False),
                  (dy["diMuon_pt"][in_mc], dy["weight"][in_mc], STYLE_RW, False)]
        title = " + ".join(f"{lo:.0f}-{hi:.0f}" for lo, hi in windows) + " GeV (shape)"
        fv.overlay(series, RECO_PT_EDGES, r"$p_T^{\mu\mu}$ [GeV]", outdir, f"data_mc_diMuon_pt_{name}", era,
                   title=title, density=True, is_data=True, ratio_label="MC / Data", logy=True)


def main():
    outdir = os.path.join(OUTDIR or str(PLOT_DIR / ERA), "")  # save_figure needs the trailing /
    os.makedirs(outdir, exist_ok=True)
    dy_files = fv.expand(DY_FILES)  # raises if a dataset has no tuples
    if any(fv.looks_like_data(f) for f in dy_files):
        raise ValueError("DY_FILES matches a data file")
    dy = load(dy_files, MC_BRANCHES, blind=False, max_events=MAX_EVENTS)
    print(f"DY: {len(dy['weight'])} events from {len(dy_files)} files")
    summary = {"era": ERA, "n_dy_files": len(dy_files)}

    for region in REGIONS:
        closure(dy, region, ERA, outdir, summary)
        theory_vs_mc(dy, region, ERA, outdir, summary)
    normalisation(dy, summary)
    reco(dy, ERA, outdir)
    handoff(dy, ERA, outdir, summary)
    if DATA_FILES:
        data = load(fv.expand(DATA_FILES), DATA_BRANCHES, blind=True, max_events=MAX_EVENTS)
        data_mc(dy, data, ERA, outdir)

    for region in REGIONS:
        print(f"{region}: stitch_zpt_norm from tuples = {summary[f'{region}_stitch_zpt_norm']:.5f}, "
              f"max |zpt_weight / (JSON x norm) - 1| = {summary[f'{region}_max_rel_dev_zpt_weight_vs_json']:.2e}")
    with open(os.path.join(outdir, "summary.json"), "w") as f:
        json.dump(summary, f, indent=2)
    print("Plots and summary.json in", outdir)


if __name__ == "__main__":
    main()
