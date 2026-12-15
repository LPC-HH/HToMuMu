#!/usr/bin/env python3
"""Sync round 2: one weighted histogram per process, mass region, category and variable.

Reads the CreateTuple outputs (one directory per dataset under TUPLES_DIR), fills a TH1D for every
<sample>__<region>__<category>__<var> with the binning of binning.json (Sumw2, overflow merged into
the last bin), and writes
    <out>/sync_histograms_<era>_<sample>.root   the TH1Ds of one process (DY, ggH, VBF, EWKZ, TTbar, Data)
    <out>/sync_histograms_<era>.json            all bins as JSON: edges, contents, errors (sqrt(sumw2))
    <out>/sync_weights_<era>.json      the weights applied per process, checked on the tuples
    <out>/sync_yields_<era>.txt        the yield per process, region and category

Usage (cmsenv):
    python3 make_sync_histograms.py                              # sync campaign (VERSION below)
    python3 make_sync_histograms.py --version v2.9 --max-files 1 # quick test on an older campaign
    python3 make_sync_histograms.py --samples DY ggH --out test_hists

Blinding: Data events with the BSC mass (diMuon_bsConstrainedMass) in 120-130 GeV are always
dropped, and so are Data events with the region mass (MASS_VARIABLE) in 120-130 GeV. SR Data
histograms therefore only hold 115-120 and 130-135 GeV.
"""

import argparse
import glob
import json
import os
import sys

import ROOT

HERE = os.path.dirname(os.path.abspath(__file__))

# ----------------------------------------------------------------------------------------------------
# Configuration: change the regions, samples and inputs here
# ----------------------------------------------------------------------------------------------------
VERSION = "v2.10sync"                  # ANALYZER_VERSION_NUMBER; the tuples are tuples_<VERSION>.0
EOS_AREA = "/eos/uscms/store/group/lpchmumu/" + os.environ.get("USER", "esledge")
ERA = "2024"

# m(mumu) used for the regions and for the "mll" histogram: the BSC mass with FSR recovery and ScaRe
MASS_VARIABLE = "diMuon_bsConstrainedMass"

# Mass regions in m(mumu) [GeV]: a region is a union of [low, high) windows.
# TODO: confirm the ZSB/HSB/SR windows with the other group.
REGIONS = {
    "ZSB": [(70.0, 110.0)],                  # Z sideband
    "HSB": [(110.0, 115.0), (135.0, 150.0)], # Higgs sidebands
    "SR":  [(115.0, 135.0)],                 # signal region (Data: 120-130 blinded, see BLIND_WINDOW)
}
BLIND_WINDOW = (120.0, 130.0)  # never filled for Data, whatever the region

# Categories (binning.json "categories") -> selection on the CreateTuple flags
CATEGORIES = {
    "ggF": "is_ggH_category == 1",
    "VBF": "is_VBF_category == 1",
}

# Process -> dataset directories under TUPLES_DIR (glob patterns). Extensions (_ext*) are normalised
# together by CreateTuple (h_sumOfgenWeight_sample), so they are simply added here.
SAMPLES = {
    "DY":    ["DYto2Mu-2Jets_MLL-50_Summer24",          # inclusive aMC@NLO, stitched with:
              "DYto2Mu-2Jets_105to160_Summer24", "DYto2Mu-2Jets_105to160_Summer24_ext*",
              "DYto2Mu-2Jets_105to160_VBFFilter_Summer24"],
    "ggH":   ["GluGluH_amc_Summer24", "GluGluH_amc_Summer24_ext*"],
    "VBF":   ["VBF_Summer24", "VBF_Summer24_ext*"],
    "EWKZ":  ["EWK_2Mu2J_pythia_Summer24", "EWK_2Mu2J_pythia_Summer24_ext*"],
    "TTbar": ["TTto2L2Nu_Summer24", "TTtoLNu2Q_Summer24", "TTto4Q_Summer24"],
    "Data":  ["Muon0_2024*", "Muon1_2024*"],
}

# binning.json variable -> (tuple expression, minimum number of jets for it to exist).
# Jets that do not exist are stored as 0 in the tuples, so they are not filled.
VARIABLES = {
    "mu1_pt":   ("mu1_bsConstrainedPt", 0),  # BSC + ScaRe + FSR
    "mu2_pt":   ("mu2_bsConstrainedPt", 0),
    "mu1_eta":  ("mu1_eta", 0),
    "mu2_eta":  ("mu2_eta", 0),
    "mll":      (MASS_VARIABLE, 0),
    "ptll":     ("diMuon_bsConstrainedPt", 0),
    "etall":    ("diMuon_eta", 0),
    "jet1_pt":  ("leading_jet_pt", 1),
    "jet2_pt":  ("subleading_jet_pt", 2),
    "jet1_eta": ("leading_jet_eta", 1),
    "jet2_eta": ("subleading_jet_eta", 2),
    "jet1_phi": ("leading_jet_phi", 1),
    "jet2_phi": ("subleading_jet_phi", 2),
    "mjj":      ("diJet_mass", 2),
    "ptjj":     ("diJet_pt", 2),
    "etajj":    ("diJet_eta", 2),
}

# Weight components stored by CreateTuple; for MC, weight = gen_weight * pileup_weight * scale_factor
# * mu_trig_eff_SF * mu_ID_eff_SF * mu_ISO_eff_SF * stitch_weight * zpt_weight (Data: weight = 1)
WEIGHT_COMPONENTS = {
    "scale_factor":   "xs * lumi / sum(gen weights)",
    "gen_weight":     "generator weight (sign and magnitude)",
    "pileup_weight":  "pileup",
    "mu_ID_eff_SF":   "muon ID SF",
    "mu_ISO_eff_SF":  "muon isolation SF",
    "mu_trig_eff_SF": "muon trigger SF",
    "stitch_weight":  "DY stitching fraction",
    "zpt_weight":     "DY pT(ll) reweighting (DYTurbo / MC, shape only)",
}
# ----------------------------------------------------------------------------------------------------


def in_windows(var, windows):
    return "(" + " || ".join(f"({var} >= {lo} && {var} < {hi})" for lo, hi in windows) + ")"


def blinding_veto(mass_variable):
    lo, hi = BLIND_WINDOW
    veto = f"!({{v}} >= {lo} && {{v}} <= {hi})"
    cut = veto.format(v="diMuon_bsConstrainedMass")
    if mass_variable != "diMuon_bsConstrainedMass":
        cut += " && " + veto.format(v=mass_variable)
    return cut


XROOTD = "root://cmseos.fnal.gov/"


def to_xrootd(path):
    """/eos/uscms/store/... -> root://cmseos.fnal.gov//store/... (2-3x faster than reading through the FUSE mount)"""
    return XROOTD + path[len("/eos/uscms"):] if path.startswith("/eos/uscms/") else path


def find_files(tuples_dir, patterns, max_files):
    files, dirs = [], []
    for pattern in patterns:
        for d in sorted(glob.glob(os.path.join(tuples_dir, pattern))):
            if not os.path.isdir(d) or d in dirs:
                continue
            found = sorted(glob.glob(os.path.join(d, "*.root")))
            if max_files:
                found = found[:max_files]
            dirs.append(d)
            files += found
    return dirs, files


def merge_overflow(h):
    n = h.GetNbinsX()
    h.SetBinContent(n, h.GetBinContent(n) + h.GetBinContent(n + 1))
    h.SetBinError(n, (h.GetBinError(n) ** 2 + h.GetBinError(n + 1) ** 2) ** 0.5)
    h.SetBinContent(n + 1, 0.)
    h.SetBinError(n + 1, 0.)


def to_json(h):
    n = h.GetNbinsX()
    return {
        "edges": [h.GetBinLowEdge(i) for i in range(1, n + 2)],
        "contents": [h.GetBinContent(i) for i in range(1, n + 1)],
        "errors": [h.GetBinError(i) for i in range(1, n + 1)],
        "underflow": h.GetBinContent(0),
        "integral": h.Integral(1, n),
        "entries": h.GetEntries(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", default=VERSION, help="analyzer version (default %(default)s)")
    parser.add_argument("--tuples-dir", help="override the tuple directory")
    parser.add_argument("--binning", default=os.path.join(HERE, "binning.json"))
    parser.add_argument("--samples", nargs="+", default=list(SAMPLES), choices=list(SAMPLES))
    parser.add_argument("--out", default=os.path.join(HERE, "histograms"))
    parser.add_argument("--max-files", type=int, default=0, help="files per dataset (0: all), for tests")
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--no-xrootd", action="store_true", help="read through the /eos FUSE mount instead of xrootd")
    parser.add_argument("--allow-missing", action="store_true",
                        help="skip variables/weight checks whose branches are missing (tests on older tuples)")
    args = parser.parse_args()

    tuples_dir = args.tuples_dir or f"{EOS_AREA}/analyzer_HiggsMuMu_{args.version}/tuples_{args.version}.0"
    with open(args.binning) as f:
        binning = json.load(f)
    unknown = [v for v in binning["variables"] if v not in VARIABLES]
    if unknown:
        sys.exit(f"binning.json variables without a tuple expression in VARIABLES: {unknown}")
    unknown = [c for c in binning["categories"] if c not in CATEGORIES]
    if unknown:
        sys.exit(f"binning.json categories without a selection in CATEGORIES: {unknown}")

    if args.threads > 1:
        ROOT.EnableImplicitMT(args.threads)
    ROOT.TH1.SetDefaultSumw2(True)
    os.makedirs(args.out, exist_ok=True)
    tag = ERA + ("_test" if args.max_files else "")

    print(f"Tuples: {tuples_dir}")
    print(f"Mass variable: {MASS_VARIABLE}")
    for region, windows in REGIONS.items():
        print(f"  {region}: " + " U ".join(f"[{lo:g}, {hi:g})" for lo, hi in windows))
    print(f"  Data blinded in [{BLIND_WINDOW[0]:g}, {BLIND_WINDOW[1]:g}] GeV")

    results, weights_report, datasets_used = {}, {}, {}
    for sample in args.samples:
        dirs, files = find_files(tuples_dir, SAMPLES[sample], args.max_files)
        print(f"\n----- {sample}: {len(dirs)} datasets, {len(files)} files")
        for d in dirs:
            print("    " + os.path.basename(d))
        if not files:
            print("    [WARNING] no input files, skipping")
            continue
        datasets_used[sample] = [os.path.basename(d) for d in dirs]
        is_data = sample == "Data"

        df = ROOT.RDataFrame("tree_output", files if args.no_xrootd else [to_xrootd(f) for f in files])
        columns = set(str(c) for c in df.GetColumnNames())
        needed = {var: expr for var, (expr, _) in VARIABLES.items() if var in binning["variables"]}
        missing_vars = [v for v, expr in needed.items() if expr not in columns]
        components = [c for c in WEIGHT_COMPONENTS if c in columns]
        missing = missing_vars + [c for c in WEIGHT_COMPONENTS if c not in columns and not is_data]
        if missing:
            if not args.allow_missing:
                sys.exit(f"[ERROR] {sample}: branches missing from the tuples: {missing}")
            print(f"    [WARNING] missing branches, not filled/checked: {missing}")
        if is_data:
            df = df.Filter(blinding_veto(MASS_VARIABLE), "blinding")
        weight = "1.0" if is_data else "weight"
        df = df.Define("w_sync", f"(double)({weight})")

        # Weight bookkeeping (MC): which components differ from 1, and the check that weight is their product
        checks = {}
        if not is_data:
            product = " * ".join(f"(double){c}" for c in components)
            dfw = df.Define("w_rel_diff", f"weight != 0 ? std::abs({product} / (double)weight - 1.) : 0.")
            checks["max_rel_diff"] = dfw.Max("w_rel_diff")
            for c in components:
                checks[c] = (df.Min(c), df.Max(c))

        booked = {}
        for region, windows in REGIONS.items():
            df_r = df.Filter(in_windows(MASS_VARIABLE, windows), region)
            for category in binning["categories"]:
                df_rc = df_r.Filter(CATEGORIES[category], f"{region}_{category}")
                booked[(region, category, "__yield__")] = df_rc.Sum("w_sync")
                for var, spec in binning["variables"].items():
                    if var in missing_vars:
                        continue
                    expression, min_jets = VARIABLES[var]
                    df_v = df_rc.Filter(f"n_jet >= {min_jets}") if min_jets else df_rc
                    name = binning["naming"].replace("<sample>", sample).replace("<region>", region) \
                        .replace("<category>", category).replace("<var>", var)
                    edges = ROOT.std.vector("double")(spec["edges"])
                    model = ROOT.RDF.TH1DModel(name, f"{name};{spec['label']};weighted events",
                                               len(spec["edges"]) - 1, edges.data())
                    column = "v_" + var
                    df_v = df_v.Define(column, f"(double)({expression})")
                    booked[(region, category, var)] = df_v.Histo1D(model, column, "w_sync")

        ROOT.RDF.RunGraphs([b for b in booked.values()])  # one event loop per sample

        for key, b in booked.items():
            if key[2] == "__yield__":
                results.setdefault(sample, {}).setdefault("yields", {})[f"{key[0]}__{key[1]}"] = b.GetValue()
                continue
            h = b.GetValue().Clone()
            h.SetDirectory(0)
            merge_overflow(h)
            results.setdefault(sample, {}).setdefault("hists", {})[h.GetName()] = h

        if is_data:
            weights_report[sample] = {"applied": ["none (weight = 1)"],
                                      "blinding": f"{MASS_VARIABLE} and diMuon_bsConstrainedMass not in "
                                                  f"[{BLIND_WINDOW[0]:g}, {BLIND_WINDOW[1]:g}] GeV"}
        else:
            ranges = {c: (checks[c][0].GetValue(), checks[c][1].GetValue()) for c in components}
            applied = [f"{c}: {WEIGHT_COMPONENTS[c]}" for c, (lo, hi) in ranges.items() if not (lo == 1 and hi == 1)]
            not_applied = [c for c, (lo, hi) in ranges.items() if lo == 1 and hi == 1]
            weights_report[sample] = {
                "applied": applied,
                "equal_to_1": not_applied,
                "ranges": {c: list(r) for c, r in ranges.items()},
                "max_rel_diff_weight_vs_product": checks["max_rel_diff"].GetValue(),
            }
            if sample == "DY":
                weights_report[sample]["normalisation"] = (
                    "inclusive DYto2Mu-2Jets_MLL-50 normalised to the NNLO QCD + NLO EW cross section, 2094.2 pb "
                    "(aMC@NLO 2229.33 pb: factor 0.9394), through scale_factor; 105to160 and VBFFilter are "
                    "stitched to it (scripts/compute_DY_stitching.py --inclusive)")

    # Outputs
    hist_json = {"binning": os.path.basename(args.binning), "mass_variable": MASS_VARIABLE,
                 "regions": {r: w for r, w in REGIONS.items()}, "blind_window_data": BLIND_WINDOW,
                 "overflow": "merged into last bin", "histograms": {}}
    root_paths = []
    for sample in results:  # one ROOT file per process
        root_paths.append(os.path.join(args.out, f"sync_histograms_{tag}_{sample}.root"))
        out = ROOT.TFile(root_paths[-1], "RECREATE")
        for name, h in results[sample]["hists"].items():
            h.Write()
            hist_json["histograms"][name] = to_json(h)
        out.Close()
    with open(os.path.join(args.out, f"sync_histograms_{tag}.json"), "w") as f:
        json.dump(hist_json, f, indent=1)
    with open(os.path.join(args.out, f"sync_weights_{tag}.json"), "w") as f:
        json.dump({"tuples": tuples_dir, "datasets": datasets_used, "weights": weights_report}, f, indent=1)

    columns = [f"{r}__{c}" for r in REGIONS for c in binning["categories"]]
    lines = [f"{'sample':<8}" + "".join(f"{c:>15}" for c in columns)]
    for sample in results:
        y = results[sample]["yields"]
        lines.append(f"{sample:<8}" + "".join(f"{y[c]:>15.2f}" for c in columns))
    with open(os.path.join(args.out, f"sync_yields_{tag}.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")

    print("\nWeights applied per process:")
    for sample, report in weights_report.items():
        print(f"  {sample}: " + "; ".join(report["applied"]))
        if "max_rel_diff_weight_vs_product" in report:
            print(f"      weight vs product of components, max relative difference: "
                  f"{report['max_rel_diff_weight_vs_product']:.2e}")
    print("\nYields:\n" + "\n".join(lines))
    print("\nWrote\n  " + "\n  ".join(root_paths) +
          f"\n  + sync_histograms_{tag}.json, sync_weights_{tag}.json, sync_yields_{tag}.txt in {args.out}")


if __name__ == "__main__":
    main()
