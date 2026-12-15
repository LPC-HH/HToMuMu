#ifndef LIB_RUN3CONTANTS_H
#define LIB_RUN3CONTANTS_H

#include <TString.h>
#include <map>

// H -> mumu branching ratio (YR / sync CSV, M125). Also hardcoded in scripts/split_tuples.py (branching_ratio)
// and python/fits/fit_config.py (BR_HMM): change them together.
constexpr float H_TO_MUMU_BRANCHING_RATIO = 2.16e-4;

//// Luminosity in fb-1
const std::map<TString, float> LUMINOSITY = {
    {"2022B", 0.09656}, {"2022C", 5.0104},   {"2022D", 2.9700},
    {"2022E", 5.8070},  {"2022F", 17.7819},  {"2022G", 3.0828},
    {"2022", 7.9804},   {"2022EE", 26.6717}, {"2023", 17.96},
    {"2023BPix", 9.68}, {"2024", 109.95},    {"2025", 110.63},
    {"2026",  25.84}

};

//// Cross section in pb
const std::map<TString, float> CROSS_SECTION = {
    //********************//
    //     Background     //
    //********************//
    // ***** DY ***** //
    // {"DYJetstoLL", 6244.8},
    {"DYto2L-2Jets", 6688.0},
    {"DY50to120", 2219.},
    {"DY120to200", 21.65},
    {"DYto2L-2Jets_0J", 5378.},
    {"DYto2L-2Jets_1J", 1017.},
    {"DYto2L-2Jets_2J", 385.5},
    // [TODO]: GenXSecAnalyzer on these mumu-only FxFx samples reports the ll (ee+mumu+tautau) cross section
    // Use the single-flavor FxFx values from sample.xlsx. Keep numeric literals for compute_DY_stitching.py.
    {"DYto2Mu-2Jets_0J", 1792.67},
    {"DYto2Mu-2Jets_1J", 339.0},
    {"DYto2Mu-2Jets_2J", 128.5},
    {"DYto2Mu-2Jets_105to160", 49.03},
    {"DYto2Mu-2Jets_105to160_VBFFilter", 3.105},
    // Inclusive MLL > 50 (sync round 2): MATRIX NNLO QCD + NLO EW, m(ll) > 50, one lepton flavour
    {"DYto2Mu-2Jets_MLL-50", 2094.2},
    // ***** EWK ***** //
    {"EWK_2L2J", 1.418},
    {"EWK_2Mu2J", 0.0635},
    {"EWK_2Mu2J_pythia", 0.0635},
    // ***** TT ***** //
    {"TTto2L2Nu", 98.0963},
    {"TTtoLNu2Q", 405.81},
    {"TTto4Q", 419.694},  // sync CSV: 923.6 x 0.6741 x 0.6741 (TtbarNNLO)
    {"TWminusto2L2Nu", 4.6633},
    // {"TWminusto4Q", 35.99},
    {"TWminustoLNu2Q", 19.2914},
    {"TbarWplusto2L2Nu", 4.67263},
    // {"TbarWplusto4Q", -1},
    {"TbarWplustoLNu2Q", 19.33},
    // {"TbarQto2Q-t-channel", 78.56},
    {"TbarQtoLNu-t-channel", 78.56},
    // {"TQbarto2Q-t-channel", -1},
    {"TQbartoLNu-t-channel", 130.0},
    {"TbarBQ_t_channel_4FS", 87.2},
    {"TBbarQ_t_channel_4FS", 145.0},
    {"TBbartoLplusNuBbar-s-channel", 2.36082},
    {"TbarBtoLminusNuB-s-channel", 1.47763},
    // ***** Diboson ***** //
    {"WWto2L2Nu", 11.79},
    // {"WWto4Q", -1},
    // {"WWtoLNu2Q", -1},
    {"WZto2L2Q", 7.568},
    {"WZto3LNu", 4.924},
    // {"WZtoLNu2Q", 15.87},
    {"ZZto2L2Nu", 1.031},
    {"ZZto2L2Q", 6.788},
    {"ZZto4L", 1.39},
    // ***** TriBoson ***** //
    {"ZZZ", 0.01591},
    {"WZZ", 0.06206},
    {"WWZ_4F", 0.1851},
    {"WWW_4F", 0.2328},

    //********************//
    //       Signal       //
    //********************//
    // ggH and VBF use the branching fraction in the workbook's M125 expressions.
    {"ggH", 51.72 * H_TO_MUMU_BRANCHING_RATIO},
    {"GluGluH_amc", 51.72 * H_TO_MUMU_BRANCHING_RATIO},  // aMC@NLO ggH (sync round 2): same as ggH
    {"VBF", 4.112 * H_TO_MUMU_BRANCHING_RATIO},
    {"ttH", 0.57 * H_TO_MUMU_BRANCHING_RATIO},
    {"WplusH", 0.8889 * H_TO_MUMU_BRANCHING_RATIO},
    {"WminusH", 0.5677 * H_TO_MUMU_BRANCHING_RATIO},
    {"ZH", 0.9439 * H_TO_MUMU_BRANCHING_RATIO},

    //********************//
    //  Dummy data value  //
    //********************//
    {"Data", -1},
    {"DoubleMuon_2022C", -1},
    {"Muon_2022C", -1},
    {"Muon_2022D", -1},
    {"SingleMuon_2022C", -1},
    {"Muon_2022E", -1},
    {"Muon_2022F", -1},
    {"Muon_2022G", -1},
    {"Muon0_2023B", -1},
    {"Muon0_2023C_v1", -1},
    {"Muon0_2023C_v2", -1},
    {"Muon0_2023C_v3", -1},
    {"Muon0_2023C_v4", -1},
    {"Muon1_2023B", -1},
    {"Muon1_2023C_v1", -1},
    {"Muon1_2023C_v2", -1},
    {"Muon1_2023C_v3", -1},
    {"Muon1_2023C_v4", -1},
    {"Muon0_2023D_v1", -1},
    {"Muon0_2023D_v2", -1},
    {"Muon1_2023D_v1", -1},
    {"Muon1_2023D_v2", -1},
    {"Muon0_2024B", -1},
    {"Muon0_2024C", -1},
    {"Muon0_2024D", -1},
    {"Muon0_2024E", -1},
    {"Muon0_2024F", -1},
    {"Muon0_2024G", -1},
    {"Muon0_2024H", -1},
    {"Muon0_2024I_v1", -1},
    {"Muon0_2024I_v2", -1},
    {"Muon1_2024B", -1},
    {"Muon1_2024C", -1},
    {"Muon1_2024D", -1},
    {"Muon1_2024E", -1},
    {"Muon1_2024F", -1},
    {"Muon1_2024G", -1},
    {"Muon1_2024H", -1},
    {"Muon1_2024I_v1", -1},
    {"Muon1_2024I_v2", -1},
    {"Muon0_2025B", -1},
    {"Muon0_2025C_v1", -1},
    {"Muon0_2025C_v2", -1},
    {"Muon0_2025D", -1},
    {"Muon0_2025E", -1},
    {"Muon0_2025F_v1", -1},
    {"Muon0_2025F_v2", -1},
    {"Muon0_2025G", -1},
    {"Muon1_2025B", -1},
    {"Muon1_2025C_v1", -1},
    {"Muon1_2025C_v2", -1},
    {"Muon1_2025D", -1},
    {"Muon1_2025E", -1},
    {"Muon1_2025F_v1", -1},
    {"Muon1_2025F_v2", -1},
    {"Muon1_2025G", -1},
    {"Muon0_2026A", -1},
    {"Muon0_2026B", -1},
    {"Muon0_2026C", -1},
    {"Muon0_2026D", -1},
    {"Muon1_2026A", -1},
    {"Muon1_2026B", -1},
    {"Muon1_2026C", -1},
    {"Muon1_2026D", -1},
    {"Muon2_2026A", -1},
    {"Muon2_2026B", -1},
    {"Muon2_2026C", -1},
    {"Muon2_2026D", -1},
    {"Muon3_2026A", -1},
    {"Muon3_2026B", -1},
    {"Muon3_2026C", -1},
    {"Muon3_2026D", -1},

};

#endif // LIB_RUN3CONTANTS_H
