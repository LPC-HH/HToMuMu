from utils.sim_vs_data import (
    JET_BINS,
    draw_data_and_simul_and_ratio,
    fill_histograms,
    read_plot_histograms,
)
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "python"))
from bdt_categories_io import load_bdt_categories, get_bdt_cuts, variant_dir_suffix

# -v/--variant <label>: read the BDT_score/<channel><suffix>/ tuples of a train.py variant
dir_suffix = ""
for variant_flag in ("-v", "--variant"):
    if variant_flag in sys.argv:
        i = sys.argv.index(variant_flag)
        if i + 1 >= len(sys.argv):
            print(variant_flag + " needs a variant label (e.g. asimovFitflatMassRes)")
            sys.exit(1)
        dir_suffix = variant_dir_suffix(sys.argv[i + 1])
        del sys.argv[i:i + 2]

split_by_jets = "-jets" in sys.argv
if split_by_jets:
    sys.argv.remove("-jets")

production_channel = ""
bdt_subset = ""
use_categories = False
version = "3.0.0"

if len(sys.argv) >= 2:
    production_channel = sys.argv[1]

    if production_channel not in ["ggH", "VBF", "ggHreCat", "VBFreCat"]:
        print("ERROR: channel must be ggH or VBF")
        sys.exit(1)

    print("You selected " + production_channel + " channel")

    if "--categories" in sys.argv:
        use_categories = True
        bdt_subset = "BFull_SNottH"
        print("Using BDT categories" + (f" of variant {dir_suffix}" if dir_suffix else ""))
    else:
        print("Using inclusive " + production_channel + " category")

else:
    print("Production channel was not selected. Using all the events")


# ordered from bottom to top in the plot, so order it from lower to bigger cross section
background_sources = [
    "EWK",
    "DiBoson",
    "TT",
    "DY",
]

signal_sources = [
    "ggH",
    "VBF",
    #"ttH",
]
bdt_categories_info = load_bdt_categories()
bdt_mass_variable = "diMuon_bsConstrainedMass"

variablesBDT = [
    ## DiMuon variables
    #"diMuon_mass",
    # "diMuon_mass_full_range",
     "diMuon_bsConstrainedMass",
    "diMuon_rapidity",
    "diMuon_eta",
    "diMuon_bsConstrainedPt",
    "diMuon_phi",
    #"relative_diMuon_mass_error",
    "relative_diMuon_bsConstrainedMass_error",
    ## Muon variables
    #"mu1_pt_mass_ratio",
    #"mu2_pt_mass_ratio",
    "mu1_bsConstrainedPt_mass_ratio",
    "mu2_bsConstrainedPt_mass_ratio",
    "mu1_eta",
    "mu2_eta",
    "phi_CS",
    "cos_theta_CS",
    "mu1_bsConstrainedPt",
    "mu2_bsConstrainedPt",
    ## Jet variables
    "n_jet",
    "leading_jet_pt",
    "subleading_jet_pt",
    "leading_jet_eta",
    ## diJet variables
    "diJet_mass",
    "delta_eta_diJet",
    "delta_phi_diJet",
    "z_zeppenfeld",
    "min_delta_eta_diMuon_jet",
    "min_delta_phi_diMuon_jet",
    ## VBF required
    "pt_balance",
    "pt_centrality",
    "n_SoftJet_pt2",
    "HT",
]

variables = [
    ## DiMuon variables
    #"diMuon_mass",
    # "diMuon_mass_full_range",
    "diMuon_bsConstrainedMass",
    # "diMuon_mass_Z",
    # "diMuon_bsConstrainedMass_Z",
    "diMuon_rapidity",
    "diMuon_eta",
    #"diMuon_pt",
    "diMuon_bsConstrainedPt",
    "diMuon_phi",
    #"relative_diMuon_mass_error",
    "relative_diMuon_bsConstrainedMass_error",
    ## Muon variables
    #"mu1_pt_mass_ratio",
    #"mu2_pt_mass_ratio",
    "mu1_bsConstrainedPt_mass_ratio",
    "mu2_bsConstrainedPt_mass_ratio",
    "mu1_eta",
    "mu2_eta",
    "phi_CS",
    "cos_theta_CS",
    #"mu1_pt",
    #"mu2_pt",
    #"mu1_ptErr",
    #"mu2_ptErr",
    "mu1_bsConstrainedPt",
    "mu2_bsConstrainedPt",
    "mu1_bsConstrainedPtErr",
    "mu2_bsConstrainedPtErr",
    ## Jet variables
    "n_jet",
    "leading_jet_pt",
    "leading_jet_eta",
    "leading_jet_mass",
    "leading_jet_area",
    "leading_jet_btagPNetQvG",
    #"leading_jet_btagUParTAK4QvG"   ,
    #"leading_jet_btagDeepFlavQG",
    #"leading_jet_chEmEF",
    #"leading_jet_chHEF",
    #"leading_jet_neEmEF",
    #"leading_jet_neHEF",
    "leading_jet_nConstituents",
    "leading_jet_chMultiplicity",
    "leading_jet_neMultiplicity",
    ## subleading
    "subleading_jet_pt",
    "subleading_jet_eta",
    "subleading_jet_mass",
    "subleading_jet_area",
    "subleading_jet_btagPNetQvG",
    #"subleading_jet_btagUParTAK4QvG",
    #"subleading_jet_btagDeepFlavQG",
    #"subleading_jet_chEmEF",
    #"subleading_jet_chHEF",
    #"subleading_jet_neEmEF",
    #"subleading_jet_neHEF",
    "subleading_jet_nConstituents",
    "subleading_jet_chMultiplicity",
    "subleading_jet_neMultiplicity",
    ## diJet variables
    "diJet_mass",
    "delta_eta_diJet",
    "delta_phi_diJet",
    "z_zeppenfeld",
    "min_delta_eta_diMuon_jet",
    "min_delta_phi_diMuon_jet",
    ## VBF required
    "pt_balance",
    "pt_centrality",
    "n_SoftJet_pt2",
    #"n_SoftJet_pt5",
    #"n_SoftJet_pt10",
    "HT",
    #"HT_pt2",
    #"HT_pt5",
    #"HT_pt10",
]

# variables = ["leading_jet_eta", "subleading_jet_eta", "diMuon_bsConstrainedMass"]
# variables = [f"BDT_{production_channel}"]
# variables = ["leading_jet_eta", "leading_jet_pt"]

# eras = ["2022EE", "2022", "2023", "2023BPix", "2024"]#, "2025"]
# eras = ["2025","2024", "Combined"]
eras = ["Combined"]
#eras = ["2025"]

# BDT scores (and any variant) only exist in the BDT_score tuples
if use_categories or dir_suffix or any(v.startswith("BDT_") for v in variables):
    bdt_subset = "BFull_SNottH"

for era in eras:
    bdt_cuts = []
    category_boundaries = None
    if production_channel != "" and use_categories:
        bdt_cuts = get_bdt_cuts(
            bdt_categories_info, production_channel + dir_suffix, era, bdt_subset, bdt_mass_variable
        )
    elif production_channel != "":
        # Inclusive BDT plot: mark the category boundaries if they exist
        try:
            category_boundaries = get_bdt_cuts(
                bdt_categories_info, production_channel + dir_suffix, era, bdt_subset, bdt_mass_variable
            )
        except KeyError:
            print("No BDT category boundaries found for " + production_channel + dir_suffix + ", not drawing them")
    groups = {}
    histograms_by_jet_bin = {}
    for jet_bin in (JET_BINS if split_by_jets else (None,)):
        plot_variables = variables
        if jet_bin is not None:
            plot_variables = list(dict.fromkeys([*variables, bdt_mass_variable]))
        if jet_bin == "0jets":
            continue
            plot_variables = [
                variable for variable in plot_variables
                if not variable.startswith(("leading_jet_", "subleading_jet_"))
            ]
        elif jet_bin == "1jet":
            plot_variables = [
                variable for variable in plot_variables
                if not variable.startswith("subleading_jet_")
            ]

        histograms_by_jet_bin[jet_bin] = read_plot_histograms(
            plot_variables, era, background_sources, signal_sources, True,
            production_channel, bdt_cuts, bdt_subset, bdt_dir_suffix=dir_suffix,
            version=version,
            jet_bin=jet_bin,
            groups=groups,
        )
    fill_histograms(groups)
    for jet_bin, histograms in histograms_by_jet_bin.items():
        for variable, variable_histograms in histograms.items():
            print(production_channel)
            draw_data_and_simul_and_ratio(
                variable,
                era,
                background_sources,
                signal_sources,
                True,
                production_channel,
                bdt_cuts,
                bdt_subset,
                bdt_dir_suffix=dir_suffix,
                jet_pT_study=False,
                version=version,
                category_boundaries=category_boundaries if variable.startswith("BDT_") else None,
                histograms=variable_histograms,
                jet_bin=jet_bin,
            )

    # draw_data_and_simul_and_ratio("PV", era, background_sources, signal_sources)
    # draw_data_and_simul_and_ratio("rho", era, background_sources, signal_sources)
    # draw_data_and_simul_and_ratio(
        # "PV", era, background_sources, signal_sources, use_puweight=False
    # )
    # draw_data_and_simul_and_ratio(
       # "rho", era, background_sources, signal_sources, use_puweight=False
    # )
