#!/usr/bin/env python3
"""DY check for the sync round 2: Data/MC with and without the Z pT reweighting, and per DY dataset.

Fills the DY histograms once per DY dataset (inclusive MLL-50, 105to160 (+ext1), 105to160 VBFFilter),
each with `weight` and with `weight_no_zpt`. Data, TTbar and EWKZ are taken from the
make_sync_histograms.py outputs (histograms/sync_histograms_<era>_<sample>.root), so only DY is reread.

Outputs (histograms/dy_check/):
    dy_zpt_check_<era>.root          DY__<dataset>__<zpt|nozpt>__<region>__<category>__<var>
                                     + zpt_profile__<dataset>: mean zpt_weight against gen_Vpt
    dy_zpt_check_<era>_yields.txt    DY yields with/without the Z pT weight, per dataset, and Data/MC
    plots/ratio_<region>__<category>__<var>.png     Data vs MC (DY with and without the Z pT weight)
    plots/composition_<region>__<category>__<var>.png  DY split by dataset (with the Z pT weight)
    plots/zpt_profile.png                            mean zpt_weight against gen V pT, per dataset

Usage (cmsenv):
    python3 check_dy_zpt.py                 # fill + plot
    python3 check_dy_zpt.py --plot-only     # replot from dy_zpt_check_<era>.root
"""

import argparse
import json
import os
import warnings

import ROOT

import make_sync_histograms as sync

warnings.filterwarnings("ignore", message="Data has no positive values")
HERE = os.path.dirname(os.path.abspath(__file__))

# DY datasets checked separately (glob patterns under the tuple directory)
DY_DATASETS = {
    "MLL50":      ["DYto2Mu-2Jets_MLL-50_Summer24"],
    "105to160":   ["DYto2Mu-2Jets_105to160_Summer24", "DYto2Mu-2Jets_105to160_Summer24_ext*"],
    "VBFFilter":  ["DYto2Mu-2Jets_105to160_VBFFilter_Summer24"],
}
VARIABLES = ["ptll", "mu1_pt", "mu2_pt", "etall", "mll", "jet1_pt", "mjj"]
REGIONS = ["ZSB", "HSB"]                 # SR is blinded for Data: no Data/MC comparison there
OTHER_BACKGROUNDS = ["TTbar", "EWKZ"]
GEN_VPT_BINS = [0, 2, 4, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50, 60, 80, 100, 130, 170, 250, 400]


def fill(args, binning, tuples_dir, out_path):
    if args.threads > 1:
        ROOT.EnableImplicitMT(args.threads)
    ROOT.TH1.SetDefaultSumw2(True)
    results = []
    for label, patterns in DY_DATASETS.items():
        dirs, files = sync.find_files(tuples_dir, patterns, args.max_files)
        print(f"----- DY {label}: {len(dirs)} datasets, {len(files)} files")
        if not files:
            print("    [WARNING] no input files")
            continue
        df = ROOT.RDataFrame("tree_output", [sync.to_xrootd(f) for f in files])
        df = df.Define("w_zpt", "(double)weight").Define("w_nozpt", "(double)weight_no_zpt")
        booked = []
        vpt = ROOT.std.vector("double")(GEN_VPT_BINS)
        booked.append(df.Profile1D(ROOT.RDF.TProfile1DModel(
            f"zpt_profile__{label}", f"{label};gen V pT [GeV];mean zpt_weight", len(GEN_VPT_BINS) - 1, vpt.data()),
            "gen_Vpt", "zpt_weight", "w_nozpt"))
        for region in REGIONS:
            df_r = df.Filter(sync.in_windows(sync.MASS_VARIABLE, sync.REGIONS[region]))
            for category in binning["categories"]:
                df_rc = df_r.Filter(sync.CATEGORIES[category])
                for var in VARIABLES:
                    spec = binning["variables"][var]
                    expression, min_jets = sync.VARIABLES[var]
                    df_v = df_rc.Filter(f"n_jet >= {min_jets}") if min_jets else df_rc
                    df_v = df_v.Define("v_" + var, f"(double)({expression})")
                    edges = ROOT.std.vector("double")(spec["edges"])
                    for wname in ("zpt", "nozpt"):
                        name = f"DY__{label}__{wname}__{region}__{category}__{var}"
                        model = ROOT.RDF.TH1DModel(name, f"{name};{spec['label']};weighted events",
                                                   len(spec["edges"]) - 1, edges.data())
                        booked.append(df_v.Histo1D(model, "v_" + var, "w_" + wname))
        ROOT.RDF.RunGraphs(booked)
        for b in booked:
            h = b.GetValue().Clone()
            h.SetDirectory(0)
            if isinstance(h, ROOT.TH1D):
                sync.merge_overflow(h)
            results.append(h)
        print(f"    {len(booked)} histograms filled")
    # Open the output only now: RDataFrame opening the inputs must not change where the histograms go
    out = ROOT.TFile(out_path, "RECREATE")
    for h in results:
        out.WriteObject(h, h.GetName())
    out.Close()
    print(f"Wrote {len(results)} histograms to {out_path}")
    if not results:
        raise SystemExit("[ERROR] no histograms filled")


def read_root(path):
    import uproot
    with uproot.open(path) as f:
        return {k: (f[k].values(), f[k].errors(), f[k].axis().edges(), f[k].member("fXaxis").member("fTitle"))
                for k in f.keys(cycle=False)}


def plot(args, binning, check_path, plot_dir):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import mplhep as hep
    import numpy as np

    plt.style.use(hep.style.CMS)
    os.makedirs(plot_dir, exist_ok=True)
    dy = read_root(check_path)
    sync_hists = {}
    for s in ["Data"] + OTHER_BACKGROUNDS:
        p = os.path.join(args.hist_dir, f"sync_histograms_{args.era}_{s}.root")
        if os.path.exists(p):
            sync_hists.update(read_root(p))
        else:
            print(f"[WARNING] missing {p}")
    labels = [l for l in DY_DATASETS if any(k.startswith(f"DY__{l}__") for k in dy)]
    colors = {"MLL50": "#5790fc", "105to160": "#86c8dd", "VBFFilter": "#1845fb"}

    def cms(ax):
        hep.cms.label(ax=ax, data=True, label="Preliminary", year=args.era, lumi=109.95, com=13.6, fontsize=14)
        ax.yaxis.get_offset_text().set_x(-0.1)

    lines = [f"{'region__category':<16}{'DY zpt':>14}{'DY no zpt':>14}{'zpt/nozpt':>11}"
             f"{'Data':>12}{'Data/MC zpt':>13}{'Data/MC nozpt':>15}   DY split (zpt)"]
    for region in REGIONS:
        for category in binning["categories"]:
            for var in VARIABLES:
                key = lambda l, w: f"DY__{l}__{w}__{region}__{category}__{var}"
                if not labels or key(labels[0], "zpt") not in dy:
                    continue
                edges, xlabel = dy[key(labels[0], "zpt")][2], dy[key(labels[0], "zpt")][3]
                centers = 0.5 * (edges[1:] + edges[:-1])
                dy_w = {w: sum(dy[key(l, w)][0] for l in labels) for w in ("zpt", "nozpt")}
                dy_e = {w: np.sqrt(sum(dy[key(l, w)][1] ** 2 for l in labels)) for w in ("zpt", "nozpt")}
                other = sum((sync_hists[f"{s}__{region}__{category}__{var}"][0] for s in OTHER_BACKGROUNDS
                             if f"{s}__{region}__{category}__{var}" in sync_hists), np.zeros(len(centers)))
                data = sync_hists.get(f"Data__{region}__{category}__{var}")

                if var == "ptll":
                    split = ", ".join(f"{l} {dy[key(l, 'zpt')][0].sum():.4g}" for l in labels)
                    d = data[0].sum() if data else float("nan")
                    mz, mn = dy_w["zpt"].sum() + other.sum(), dy_w["nozpt"].sum() + other.sum()
                    lines.append(f"{region + '__' + category:<16}{dy_w['zpt'].sum():>14.6g}{dy_w['nozpt'].sum():>14.6g}"
                                 f"{dy_w['zpt'].sum() / dy_w['nozpt'].sum():>11.4f}{d:>12.6g}{d / mz:>13.4f}"
                                 f"{d / mn:>15.4f}   {split}")

                # Data vs MC with and without the Z pT weight
                fig, (ax, rax) = plt.subplots(2, 1, figsize=(7, 7.5), sharex=True,
                                              gridspec_kw={"height_ratios": [3, 1], "hspace": 0.05})
                for w, style, name in (("zpt", "-", "with Z pT weight"), ("nozpt", "--", "no Z pT weight")):
                    hep.histplot(dy_w[w] + other, edges, ax=ax, histtype="step", linestyle=style,
                                 color="#5790fc" if w == "zpt" else "#e42536", label=f"MC, {name}")
                if data is not None:
                    ax.errorbar(centers, data[0], yerr=data[1], fmt="o", ms=3, color="black", label="Data")
                    for w, color in (("zpt", "#5790fc"), ("nozpt", "#e42536")):
                        mc = dy_w[w] + other
                        with np.errstate(divide="ignore", invalid="ignore"):
                            rax.errorbar(centers, np.where(mc > 0, data[0] / mc, np.nan),
                                         yerr=np.where(mc > 0, data[1] / mc, np.nan), fmt="o", ms=3, color=color)
                rax.axhline(1, color="gray", linestyle="--", linewidth=1)
                rax.set_ylim(0.6, 1.4)
                rax.set_ylabel("Data / MC")
                rax.set_xlabel(xlabel)
                ax.set_yscale("log" if var in ("ptll", "mjj", "jet1_pt") else "linear")
                if ax.get_yscale() == "linear":
                    ax.set_ylim(bottom=0)
                ax.set_xlim(edges[0], edges[-1])
                ax.set_ylabel("Events / bin")
                ax.legend(fontsize=11, loc="upper right")
                ax.text(0.03, 0.95, f"{region}, {category}", transform=ax.transAxes, va="top", fontsize=12)
                cms(ax)
                fig.savefig(os.path.join(plot_dir, f"ratio_{region}__{category}__{var}.png"), dpi=110,
                            bbox_inches="tight")
                plt.close(fig)

                # DY composition by dataset
                fig, (ax, rax) = plt.subplots(2, 1, figsize=(7, 7.5), sharex=True,
                                              gridspec_kw={"height_ratios": [3, 1], "hspace": 0.05})
                hep.histplot([dy[key(l, "zpt")][0] for l in labels], edges, ax=ax, stack=True, histtype="fill",
                             color=[colors[l] for l in labels],
                             label=[f"{l} ({dy[key(l, 'zpt')][0].sum():.4g})" for l in labels])
                total = dy_w["zpt"]
                with np.errstate(divide="ignore", invalid="ignore"):
                    for l in labels:
                        rax.plot(centers, np.where(total > 0, dy[key(l, "zpt")][0] / total, np.nan), "o-", ms=3,
                                 color=colors[l])
                rax.set_ylim(0, 1.05)
                rax.set_ylabel("Fraction")
                rax.set_xlabel(xlabel)
                ax.set_xlim(edges[0], edges[-1])
                ax.set_ylabel("Events / bin")
                ax.legend(fontsize=11, loc="upper right")
                ax.text(0.03, 0.95, f"DY, {region}, {category}", transform=ax.transAxes, va="top", fontsize=12)
                cms(ax)
                fig.savefig(os.path.join(plot_dir, f"composition_{region}__{category}__{var}.png"), dpi=110,
                            bbox_inches="tight")
                plt.close(fig)

    # Mean zpt_weight against gen V pT, per dataset
    fig, ax = plt.subplots(figsize=(7, 6))
    for l in labels:
        v, e, edges, _ = dy[f"zpt_profile__{l}"]
        centers = 0.5 * (edges[1:] + edges[:-1])
        ax.errorbar(centers, np.where(v != 0, v, np.nan), yerr=e, fmt="o-", ms=3, color=colors[l], label=l)
    ax.axhline(1, color="gray", linestyle="--", linewidth=1)
    ax.set_xscale("log")
    ax.set_xlabel("gen V pT [GeV]")
    ax.set_ylabel("mean zpt_weight")
    ax.legend(fontsize=11)
    cms(ax)
    fig.savefig(os.path.join(plot_dir, "zpt_profile.png"), dpi=110, bbox_inches="tight")
    plt.close(fig)

    yields_path = check_path.replace(".root", "_yields.txt")
    with open(yields_path, "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nPlots in {plot_dir}\nYields in {yields_path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", default=sync.VERSION)
    parser.add_argument("--era", default=sync.ERA)
    parser.add_argument("--binning", default=os.path.join(HERE, "binning.json"))
    parser.add_argument("--hist-dir", default=os.path.join(HERE, "histograms"),
                        help="where the make_sync_histograms.py outputs are (Data, TTbar, EWKZ)")
    parser.add_argument("--out", default=os.path.join(HERE, "histograms", "dy_check"))
    parser.add_argument("--max-files", type=int, default=0)
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--plot-only", action="store_true")
    args = parser.parse_args()

    with open(args.binning) as f:
        binning = json.load(f)
    os.makedirs(args.out, exist_ok=True)
    check_path = os.path.join(args.out, f"dy_zpt_check_{args.era}{'_test' if args.max_files else ''}.root")
    if not args.plot_only:
        fill(args, binning, f"{sync.EOS_AREA}/analyzer_HiggsMuMu_{args.version}/tuples_{args.version}.0", check_path)
    plot(args, binning, check_path, os.path.join(args.out, "plots"))


if __name__ == "__main__":
    main()
