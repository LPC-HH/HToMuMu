#define HmmAnalyzer_cxx
#include "../lib/HmmAnalyzer.h"
#include <TCanvas.h>
#include <TH2.h>
#include <TStyle.h>
#include <cstring>
#include <iostream>
#include <string>
#include <vector>
#include <chrono>
#include <algorithm>
#include <cctype>
#include <stdexcept>
#include <Math/Vector4D.h>

#include "../lib/JecApplication.h"
#include "../lib/JecConfigReader.h"
#include "../lib/JetCorrector.h"
#include "../lib/JvmApplication.h"
#include "../lib/JvmConfigReader.h"
#include "../lib/LeptonEfficiencyCorrector.h"
#include "../lib/MuonScaRe.h"
#include "correction.h"

// ---------------------------------------------------------------------------------------------------------
// FSR recovery selection (Run 2 H->mumu prescription,
constexpr float FSR_PHOTON_PT_MIN = 2.0;      // producer-level (same value)
constexpr float FSR_PHOTON_ABSETA_MAX = 2.4;  // producer-level (same value)
constexpr float FSR_DR_MAX = 0.5;             // producer-level (same value)
constexpr float FSR_RELISO03_MAX = 1.8;       // analysis-level (producer: 2.0)
constexpr float FSR_DROVERET2_MAX = 0.012;    // analysis-level, GeV^-2 (producer: 0.05)
constexpr float FSR_PT_RATIO_MAX = 0.4;       // analysis-level, pT(gamma)/pT(mu), suppresses H->Z(mumu)gamma
// Muon isolation cone (pfRelIso04_all) and photon veto cone used to subtract the FSR photon from the isolation
constexpr float FSR_MUON_ISO_CONE_DR = 0.4;
constexpr float FSR_MUON_ISO_VETO_DR = 0.01;
// ---------------------------------------------------------------------------------------------------------

#ifdef MAKECINT
#pragma link C++ class vector < float> + ;
#endif
#ifdef MAKECINT
#pragma link C++ class vector < int> + ;
#endif
#ifdef MAKECINT
#pragma link C++ class vector < bool> + ;
#endif

int main(int argc, char *argv[]) {

    if (argc != 10 && argc != 11) {
        std::cerr << "Please give 9 or 10 arguments: runList outputFileName dataset "
          << "dataType(T/F) year include_Z(T/F) include_H(T/F) "
          << "muon_pt_syst" << " ifSync(T/F)" << " [ifVetoJet(T/F), default F]" << std::endl;
        return -1;
    }
    const char *inputFileList = argv[1];
    const char *outFileName = argv[2];
    const char *data = argv[3];
    // const char *is_data = argv[4];
    const bool is_data_input = *argv[4] == 'T';
    TString year_num = argv[5];
    const bool include_Z = *argv[6] == 'T';
    const bool include_H = *argv[7] == 'T';
    const std::string muon_pt_syst = NormalizeMuonPtSyst(argv[8]);
    const bool ifSync = *argv[9] == 'T';
    // Jet veto map: T removes the jets in the veto regions, F (default) vetoes the whole event
    const bool ifVetoJet = argc == 11 && *argv[10] == 'T';

    //std::cout << year_num.Data() << std::endl;

    HmmAnalyzer Hmm(inputFileList, outFileName, data, is_data_input, year_num,
                    include_Z, include_H, ifSync, ifVetoJet);
    Hmm.muon_pt_syst = muon_pt_syst;
    Hmm.apply_muon_pt_syst_to_signal =
        !is_data_input && muon_pt_syst != "nominal";
    std::cout << "Running on: " << std::endl;
    std::cout << "  Dataset: " << data << " year " << year_num << std::endl;
    std::cout << "  Era:  " << year_num << std::endl;
    std::cout << std::boolalpha;
    std::cout << "  Is data? " << is_data_input << std::endl;
    std::cout << "  Year num: " << year_num << std::endl;
    std::cout << "  Include Z? " << include_Z << std::endl;
    std::cout << "  Include H? " << include_H << std::endl;
    std::cout << "  Muon pT systematic: " << muon_pt_syst << std::endl;
    std::cout << "  Apply muon pT systematic? "
              << Hmm.apply_muon_pt_syst_to_signal << std::endl;
    std::cout << "  Synchronizing? " << ifSync << std::endl;
    std::cout << "  Jet veto map: " << (ifVetoJet ? "veto jets" : "veto events") << std::endl;

    Hmm.EventLoop();

    return 0;
}

double HmmAnalyzer::GenBosonPt(int flavour, const TLorentzVector &hard_process_pair) {
    // qT of the boson after the ISR recoil, before FSR, for the Z pT reweighting. The isHardProcess leptons are the copies
    // from before the parton shower: when Pythia writes no Z (off-shell, m above ~128 GeV, i.e. most of the 106-160 GeV
    // region) their pair keeps the LHE qT, which is 0 for a Born event. So:
    //  1. the last copy of the Z when there is one: exactly the recoiled pre-FSR boson;
    //  2. else the final-state hard-process lepton pair, dressed with the photons within dR < 0.1 (taus: their last
    //     copy, undressed). NanoAOD keeps no fromHardProcess FSR photons and prunes the intermediate (status 44/51/52)
    //     lepton copies, so the pre-FSR pair cannot be rebuilt exactly; the median agrees with case 1 to 0.05 GeV.
    for (int i = 0; i < nGenPart; i++) {
        const bool isLastCopy = GenPart_statusFlags[i] & (1 << 13);
        if (abs(GenPart_pdgId[i]) == 23 && isLastCopy)
            return GenPart_pt[i];
    }

    const int pdgId = 11 + 2 * flavour;
    TLorentzVector lepton, minus, plus;
    bool foundMinus = false, foundPlus = false;
    for (int i = 0; i < nGenPart; i++) {
        const bool fromHardProcess = GenPart_statusFlags[i] & (1 << 8);
        const bool isLastCopy = GenPart_statusFlags[i] & (1 << 13);
        if (!fromHardProcess || !isLastCopy)
            continue;
        if (GenPart_pdgId[i] == pdgId && !foundMinus) {
            minus.SetPtEtaPhiM(GenPart_pt[i], GenPart_eta[i], GenPart_phi[i], GenPart_mass[i]);
            foundMinus = true;
        } else if (GenPart_pdgId[i] == -pdgId && !foundPlus) {
            plus.SetPtEtaPhiM(GenPart_pt[i], GenPart_eta[i], GenPart_phi[i], GenPart_mass[i]);
            foundPlus = true;
        }
    }
    if (!foundMinus || !foundPlus)
        return hard_process_pair.Pt();

    TLorentzVector dressed = minus + plus;
    if (pdgId != 15) {
        TLorentzVector photon;
        for (int i = 0; i < nGenPart; i++) {
            if (GenPart_pdgId[i] != 22 || GenPart_status[i] != 1)
                continue;
            if (DeltaR(GenPart_eta[i], GenPart_phi[i], minus.Eta(), minus.Phi()) < 0.1 ||
                DeltaR(GenPart_eta[i], GenPart_phi[i], plus.Eta(), plus.Phi()) < 0.1) {
                photon.SetPtEtaPhiM(GenPart_pt[i], GenPart_eta[i], GenPart_phi[i], 0.);
                dressed += photon;
            }
        }
    }
    return dressed.Pt();
}

void HmmAnalyzer::ComputeGenStitchingInfo(float &gen_mll, bool &pass_VBF_filter, float &lhe_mll,
                                          int &lhe_n_partons, float &gen_Vpt, float &gen_Vmass) {
    // pass_VBF_filter: emulation of VBFGenJetFilter with leadJetsNoLepMass
    // gen_Vpt / gen_Vmass: the hard-process opposite-sign same-flavour lepton pair of any flavour (the Z/gamma* of
    // DY, also for its ee and tautau events), for the Z pT reweighting (lib/ZptReweight.h)
    gen_mll = FLOAT_NULL_VALUE;
    gen_Vpt = FLOAT_NULL_VALUE;
    gen_Vmass = FLOAT_NULL_VALUE;
    pass_VBF_filter = false;
    lhe_mll = FLOAT_NULL_VALUE;
    lhe_n_partons = INT_NULL_VALUE;

    if (has_LHE_info) {
        lhe_n_partons = LHE_NpNLO;
        TLorentzVector lheMuPlus, lheMuMinus;
        bool foundLheMuPlus = false;
        bool foundLheMuMinus = false;
        for (int i = 0; i < nLHEPart; i++) {
            if (LHEPart_status[i] != 1)
                continue;
            if (LHEPart_pdgId[i] == -13 && !foundLheMuPlus) {
                lheMuPlus.SetPtEtaPhiM(LHEPart_pt[i], LHEPart_eta[i], LHEPart_phi[i], LHEPart_mass[i]);
                foundLheMuPlus = true;
            } else if (LHEPart_pdgId[i] == 13 && !foundLheMuMinus) {
                lheMuMinus.SetPtEtaPhiM(LHEPart_pt[i], LHEPart_eta[i], LHEPart_phi[i], LHEPart_mass[i]);
                foundLheMuMinus = true;
            }
        }
        if (foundLheMuPlus && foundLheMuMinus)
            lhe_mll = (lheMuPlus + lheMuMinus).M();
    }

    std::vector<TLorentzVector> filteredGenLeptons;
    TLorentzVector lepVec, muPlus, muMinus;
    bool foundMuPlus = false;
    bool foundMuMinus = false;
    // first hard-process lepton / anti-lepton per flavour, index 0/1/2 = e/mu/tau
    TLorentzVector lepMinus[3], lepPlus[3];
    bool foundLepMinus[3] = {false, false, false};
    bool foundLepPlus[3] = {false, false, false};
    for (int i = 0; i < nGenPart; i++) {
        int absPdgId = abs(GenPart_pdgId[i]);
        bool isHardProcess = GenPart_statusFlags[i] & (1 << 7);
        if (!isHardProcess || !(absPdgId == 11 || absPdgId == 13 || absPdgId == 15))
            continue;
        lepVec.SetPtEtaPhiM(GenPart_pt[i], GenPart_eta[i], GenPart_phi[i], GenPart_mass[i]);
        filteredGenLeptons.push_back(lepVec);
        if (GenPart_pdgId[i] == -13 && !foundMuPlus) {
            muPlus = lepVec;
            foundMuPlus = true;
        } else if (GenPart_pdgId[i] == 13 && !foundMuMinus) {
            muMinus = lepVec;
            foundMuMinus = true;
        }
        const int flavour = (absPdgId - 11) / 2;
        if (GenPart_pdgId[i] > 0 && !foundLepMinus[flavour]) {
            lepMinus[flavour] = lepVec;
            foundLepMinus[flavour] = true;
        } else if (GenPart_pdgId[i] < 0 && !foundLepPlus[flavour]) {
            lepPlus[flavour] = lepVec;
            foundLepPlus[flavour] = true;
        }
    }
    if (foundMuPlus && foundMuMinus)
        gen_mll = (muPlus + muMinus).M();
    for (int flavour : {1, 0, 2}) {  // mu first, then e, then tau
        if (foundLepMinus[flavour] && foundLepPlus[flavour]) {
            const TLorentzVector boson = lepMinus[flavour] + lepPlus[flavour];
            // Born mass: the boost from the ISR recoil leaves it unchanged
            gen_Vmass = boson.M();
            gen_Vpt = GenBosonPt(flavour, boson);
            break;
        }
    }

    std::vector<TLorentzVector> filteredGenJets;
    TLorentzVector jetVec;
    for (int i = 0; i < nGenJet && filteredGenJets.size() < 2; i++) {
        jetVec.SetPtEtaPhiM(GenJet_pt[i], GenJet_eta[i], GenJet_phi[i], GenJet_mass[i]);
        bool lepClean = true;
        for (const auto &lepton : filteredGenLeptons) {
            if (DeltaR(lepton.Eta(), lepton.Phi(), jetVec.Eta(), jetVec.Phi()) < 0.3) {
                lepClean = false;
                break;
            }
        }
        if (lepClean)
            filteredGenJets.push_back(jetVec);
    }
    if (filteredGenJets.size() == 2 && (filteredGenJets[0] + filteredGenJets[1]).M() > 300.0)
        pass_VBF_filter = true;
}

void HmmAnalyzer::EventLoop() {
    h_isoFSRvsBare->Sumw2();
    h_isoFSRvsBare->GetXaxis()->SetBinLabel(1, "both");
    h_isoFSRvsBare->GetXaxis()->SetBinLabel(2, "FSR iso only");
    h_isoFSRvsBare->GetXaxis()->SetBinLabel(3, "bare iso only");

    if (fChain == 0)
        return;

    //read run3 muon efficiency json files
    initializeMuonScaReCorrections(yearst);

    LeptonEfficiencyCorrector corrector;
    if (!is_data){
        corrector.initializeCorrections(yearst);
    }
    //JetCorrector jetCorrector;
    //JetCorrector jetCorrector;
    //jetCorrector.initializeCorrections(yearst);

    JecConfigReader::ConfigPaths jecConfigPaths;
    jecConfigPaths.ak4 = "./data/jetCorrections/JecConfigAK4.json";
    jecConfigPaths.ak8 = "./data/jetCorrections/JecConfigAK8.json";
    JecConfigReader::JecConfig::setDefaultPaths(jecConfigPaths);

    JecConfigReader::JecConfig::setDefaultJerSmearPath(
        "./data/jetCorrections/jer_smear.json.gz");
    JvmConfigReader::JvmConfig::setDefaultConfigPath(
        "./data/jetCorrections/JvmConfig.json");

    JecConfigReader::JecConfig &jec_config =
        JecConfigReader::JecConfig::defaultInstance();
    const std::string jec_year = GetJercYear(yearst);
    const std::string jec_data_era = GetJercEra(jec_year);

    JvmConfigReader::Jvm jvm_config =
        JvmConfigReader::JvmConfig::defaultInstance().getJvmForYear(jec_year);
    JvmApplication::VetoChecker jvm_checker(jvm_config.ref, jvm_config.key);

    std::unique_ptr<JecApplication::Applier> mc_jec_applier;
    std::map<std::string, correction::Correction::Ref> jes_uncertainties;
    std::map<std::string, JecConfigReader::JerBin> jer_uncertainty;
   
   if (!is_data) {
        mc_jec_applier = std::make_unique<JecApplication::Applier>(
            JecApplication::Applier::McAK4(jec_config, jec_year, false));

        JecConfigReader::JesUncSetRefs jes_uncertainty_sets =
            jec_config.getJesUncSetsMcAK4Ref(jec_year);

        const auto &reduced_uncertainty_set = jes_uncertainty_sets.reduced;

        for (const auto &uncertainty_name : jet_jes_syst_names) {
            if (!JecSystAppliesToYear(uncertainty_name, yearst)) {
                continue;
            }

            auto uncertainty = reduced_uncertainty_set.find(uncertainty_name);

            if (uncertainty == reduced_uncertainty_set.end()) {
                throw std::runtime_error(
                    "ERROR: JES uncertainty not found in reduced set: " +
                    uncertainty_name +
                    " for year " + yearst);
            }

            jes_uncertainties.emplace(uncertainty_name, uncertainty->second);
        }

        JecConfigReader::JerUncSets jer_uncertainty_sets =
            jec_config.getJerUncSetsMcAK4(jec_year);

        const auto &jer_full_uncertainty_set = jer_uncertainty_sets.full;

        for (const auto &uncertainty_name : jet_jer_syst_names) {
            if (!JecSystAppliesToYear(uncertainty_name, yearst)) {
                continue;
            }

            auto uncertainty = jer_full_uncertainty_set.find(uncertainty_name);

            if (uncertainty == jer_full_uncertainty_set.end()) {
                throw std::runtime_error(
                    "ERROR: JER uncertainty not found in full set: " +
                    uncertainty_name +
                    " for year " + yearst);
            }

            jer_uncertainty.emplace(uncertainty_name, uncertainty->second);
        }
    }


    // btag SF
    BTagCalibration calib("deepcsv", "./data/btagSF/DeepCSV_94XSF_V3_B_F.csv");
    BTagCalibrationReader reader(BTagEntry::OP_MEDIUM, // operating point
                                 "central",            // central sys type
                                 {"up", "down"});      // other sys types

    reader.load(calib,             // calibration instance
                BTagEntry::FLAV_B, // btag flavour
                "comb");           // measurement type

    std::cout << "Btag calibration loaded" << std::endl;           
    long nentries = fChain->GetEntriesFast();
    //h_nEntries->SetBinContent(1, nentries);
    //nentries = 500;
    long nbytes = 0;
    long nb = 0;
    
    std::cout << "Number of entries to process: " << nentries << std::endl;
    auto start_time = std::chrono::high_resolution_clock::now();
    for (long jentry = 0; jentry < nentries; jentry++) {
        long ientry = LoadTree(jentry);
        if (ientry < 0)
            break;

        nb = fChain->GetEntry(jentry);
        nbytes += nb;

        if(!ifSync){
            if (!is_data && yearst == "2024" && event % 2 == 0) {
                continue;
            }
            if (!is_data && yearst == "2025" && event % 2 != 0) {
                continue;
            }
        }

        h_nEntries->Fill(0.5);
       
        //std::cout << "-------------- Entry " << jentry << " --------------" << std::endl;

        if (jentry % 5000 == 0)
            std::cout << "entry: " << jentry << std::endl;
        clearTreeVectors();

        // sum of genWeight
        float value_h_sumOfgw = h_sumOfgw->GetBinContent(1);
        // sum of genWeight and pileupweight
        float value_h_sumOfgpw = h_sumOfgpw->GetBinContent(1);
        float puWeight, puWeightUp, puWeightDown;


        if (!is_data) {
            value_h_sumOfgw = value_h_sumOfgw + genWeight;
            puWeight = getPileupWeight(Pileup_nTrueInt);
            puWeightUp = getPileupWeightUp(Pileup_nTrueInt);
            puWeightDown = getPileupWeightDown(Pileup_nTrueInt);
            h_pileup->Fill(Pileup_nPU);
            h_pileup_nTrue->Fill(Pileup_nTrueInt);

            value_h_sumOfgpw = value_h_sumOfgpw + genWeight * puWeight;

            // Before any selection, so the stitching sums cover all generated events
            bool pass_VBF_filter;
            ComputeGenStitchingInfo(t_gen_mll, pass_VBF_filter, t_LHE_mll, t_LHE_NpNLO, t_gen_Vpt, t_gen_Vmass);
            t_pass_VBF_filter = pass_VBF_filter;
            // Z pT reweighting: evaluated for every MC event (CreateTuple applies it to the DY only); the sums per
            // region over all generated events give its shape-only renormalization
            const double zpt_weight = zpt_reweighter->Weight(t_gen_Vpt, t_gen_Vmass);
            t_zpt_weight = zpt_weight;
            const int zpt_region = zpt_rw::Region(t_gen_Vmass);
            h_sumOfgw_zptRegion->Fill(zpt_region + 0.5, genWeight);
            h_sumOfgw_zptRegion_rw->Fill(zpt_region + 0.5, genWeight * zpt_weight);
            float stitch_mll = has_LHE_info ? t_LHE_mll : t_gen_mll;
            h_sumOfgw_genMll->Fill(stitch_mll, genWeight);
            if (t_pass_VBF_filter)
                h_sumOfgw_genMll_VBFFilter->Fill(stitch_mll, genWeight);
            int stitch_cell = dy_stitch::Cell(t_LHE_mll, t_LHE_NpNLO, t_pass_VBF_filter);
            h_sumOfgw_stitchCells->Fill(stitch_cell + 0.5, genWeight);
            h_sumOfgw2_stitchCells->Fill(stitch_cell + 0.5, genWeight * genWeight);

            for (unsigned int i = 0; i < nLHEPdfWeight; i++) {
                t_LHEPdfWeight->push_back(LHEPdfWeight[i]);
            }

            for (unsigned int i = 0; i < nLHEScaleWeight; i++) {
                t_LHEScaleWeight->push_back(LHEScaleWeight[i]);
            }

            for (unsigned int i = 0; i < nLHEPdfWeight; i++) {
                h_sumOfLHEPdfWeight->AddBinContent(
                    i + 1,
                    genWeight * LHEPdfWeight[i]
                );
            }

            // Sum scale weights over all events
            for (unsigned int i = 0; i < nLHEScaleWeight; i++) {
                h_sumOfLHEScaleWeight->AddBinContent(
                    i + 1,
                    genWeight * LHEScaleWeight[i]
                );
            }

        } else {
            value_h_sumOfgw = value_h_sumOfgw + 1.0;
            value_h_sumOfgpw = value_h_sumOfgpw + 1.0;
            
            t_LHEPdfWeight->assign(N_LHE_PDF_WEIGHTS, 1.0f);
            t_LHEScaleWeight->assign(N_LHE_SCALE_WEIGHTS, 1.0f);

            if (is_data) {

                for (unsigned int i = 0; i < N_LHE_PDF_WEIGHTS; i++) {
                    h_sumOfLHEPdfWeight->SetBinContent(i + 1, 1.0);
                }

                for (unsigned int i = 0; i < N_LHE_SCALE_WEIGHTS; i++) {
                    h_sumOfLHEScaleWeight->SetBinContent(i + 1, 1.0);
                }
            }


        }
        
        h_sumOfgw->SetBinContent(1, value_h_sumOfgw);
        h_sumOfgpw->SetBinContent(1, value_h_sumOfgpw);


        // Trigger selection
        bool trig_decision = (HLT_IsoMu24 == 1);

        // Run 3 noise filters
        bool run_trig_checks =
            (trig_decision &&
             Flag_goodVertices &&
             Flag_globalSuperTightHalo2016Filter &&
             Flag_EcalDeadCellTriggerPrimitiveFilter &&
             Flag_BadPFMuonFilter &&
             Flag_BadPFMuonDzFilter &&
             Flag_hfNoisyHitsFilter &&
             Flag_eeBadScFilter &&
             PV_npvsGood > 0);

        // ECAL bad calibration filter
        // 2024: use the stored flag.
        // 2022-2023: special handling may be required for prompt-reco data.
        // 2025-2026: recommendations are still under review.
        if (year == "2024") {
            run_trig_checks = run_trig_checks && Flag_ecalBadCalibFilter;
        }

        if (!run_trig_checks) {
            continue;
        }

        h_nTrigger->Fill(0.5);

        bool run_muChecks = (nMuon >= 2);

        if (!run_muChecks) {
            continue;
        }

        //add in MET variable
        t_PuppiMET_phi = PuppiMET_phi;
        t_PuppiMET_pt = PuppiMET_pt;
        t_PuppiMET_sumEt = PuppiMET_sumEt;

        int index_mu1 = INT_NULL_VALUE;
        int index_mu2 = INT_NULL_VALUE;
        std::vector<float> mu_pt_corr(nMuon, FLOAT_NULL_VALUE);
        std::vector<float> mu_ptErr_corr(nMuon, FLOAT_NULL_VALUE);
        int n_valid_muons = 0;
        bool two_valid_muons = false;
        bool trig_match = false;

        // FSR RECO
        const int n_fsr = std::max(0, std::min<int>(nFsrPhoton, sizeof(FsrPhoton_pt) / sizeof(FsrPhoton_pt[0])));
        std::vector<float> fsr_dR(n_fsr, FLOAT_NULL_VALUE);  // DeltaR(photon, its NanoAOD muon)
        auto pickFsr = [&](int nano_mu_idx, float mu_pt) {
            int best = -1;
            for (int j = 0; j < n_fsr; j++) {
                if (FsrPhoton_muonIdx[j] != nano_mu_idx || FsrPhoton_electronIdx[j] >= 0)
                    continue;
                const float dR = DeltaR(Muon_eta[nano_mu_idx], Muon_phi[nano_mu_idx],
                                        FsrPhoton_eta[j], FsrPhoton_phi[j]);
                fsr_dR[j] = dR;
                const bool pass = FsrPhoton_pt[j] > FSR_PHOTON_PT_MIN &&
                                  fabs(FsrPhoton_eta[j]) < FSR_PHOTON_ABSETA_MAX &&
                                  dR < FSR_DR_MAX &&
                                  FsrPhoton_relIso03[j] < FSR_RELISO03_MAX &&
                                  FsrPhoton_dROverEt2[j] < FSR_DROVERET2_MAX &&
                                  mu_pt > 0 && FsrPhoton_pt[j] / mu_pt < FSR_PT_RATIO_MAX;
                if (pass && (best < 0 || FsrPhoton_dROverEt2[j] < FsrPhoton_dROverEt2[best]))
                    best = j;
            }
            return best;
        };
        std::vector<int> mu_fsr_idx(nMuon, -1);
        std::vector<ROOT::Math::PtEtaPhiMVector> mu_p4_fsr(nMuon);  // dressed (muon + photon) four-vector
        std::vector<float> mu_pt_fsr(nMuon, FLOAT_NULL_VALUE);
        // pfRelIso04_all with the chosen FSR photon removed (group definition):
        //   I_rel^FSR = max(0, I_rel,04^raw * pT_mu^raw - pT_gamma) / pT_mu^ScaRe
        // pT_mu^raw = Muon_bsConstrainedPt (uncorrected BSC pT), pT_mu^ScaRe = mu_pt_corr (BSC + ScaRe).
        // Muons without a selected FSR photon inside the veto/iso cone annulus keep the bare NanoAOD isolation.
        std::vector<float> mu_iso_fsr(nMuon, FLOAT_NULL_VALUE);
        // Isolation used in the selection: FSR-subtracted, except sync mode keeps the bare NanoAOD value
        std::vector<float> mu_iso_sel(nMuon, FLOAT_NULL_VALUE);

        for (int i = 0; i < nMuon; i++) {
            const float pt_raw = Muon_bsConstrainedPt[i];

            // Nominal scale correction
            float pt_scaled = pt_scale(is_data, pt_raw, Muon_eta[i],
                                       Muon_phi[i], Muon_charge[i]);

            float pt_corr = pt_scaled;

            if (!is_data) {
                // Nominal MC smearing
                pt_corr = pt_resol(pt_scaled, Muon_eta[i], Muon_phi[i],
                                   Muon_nTrackerLayers[i],
                                   static_cast<int>(event),
                                   static_cast<int>(luminosityBlock));

                // Scale systematic
                if (apply_muon_pt_syst_to_signal &&
                    IsMuonScaleSyst(muon_pt_syst)) {
                    pt_corr = pt_scale_var(pt_corr, Muon_eta[i], Muon_phi[i],
                                           Muon_charge[i],
                                           MuonSystDirection(muon_pt_syst));
                }
                // Resolution smearring systematic
                if (apply_muon_pt_syst_to_signal &&
                    IsMuonSmearingSyst(muon_pt_syst)) {
                    pt_corr = pt_resol_var(pt_scaled, pt_corr, Muon_eta[i],
                                           MuonSystDirection(muon_pt_syst));
                }

            }

            float ptErr_corr = Muon_bsConstrainedPtErr[i];
            if (pt_raw > 0.0) {
                ptErr_corr *= pt_corr / pt_raw;
            }

            mu_pt_corr[i] = pt_corr;
            mu_ptErr_corr[i] = ptErr_corr;

            // FSR dressing
            mu_fsr_idx[i] = pickFsr(i, pt_corr);
            mu_p4_fsr[i] = ROOT::Math::PtEtaPhiMVector(pt_corr, Muon_eta[i], Muon_phi[i], MUON_MASS);
            if (mu_fsr_idx[i] >= 0) {
                const int j = mu_fsr_idx[i];
                const ROOT::Math::PtEtaPhiMVector photon(FsrPhoton_pt[j], FsrPhoton_eta[j], FsrPhoton_phi[j], 0.0);
                mu_p4_fsr[i] = ROOT::Math::PtEtaPhiMVector(mu_p4_fsr[i] + photon);
            }
            mu_pt_fsr[i] = mu_p4_fsr[i].Pt();

            {
                const int j = mu_fsr_idx[i];
                const bool photon_in_cone = j >= 0 && fsr_dR[j] > FSR_MUON_ISO_VETO_DR &&
                                            fsr_dR[j] < FSR_MUON_ISO_CONE_DR;
                mu_iso_fsr[i] = (photon_in_cone && pt_corr > 0)
                    ? std::max(0.f, Muon_pfRelIso04_all[i] * pt_raw - FsrPhoton_pt[j]) / pt_corr
                    : Muon_pfRelIso04_all[i];
                mu_iso_sel[i] = ifSync ? Muon_pfRelIso04_all[i] : mu_iso_fsr[i];
            }

        }

        // ------------------------------------------------------------------------------------------------
        // Muon selection, evaluated with two isolation definitions:
        //   FSR  : mu_iso_sel (FSR-subtracted, bare in sync mode) -> the selection the event flow uses
        //   bare : Muon_pfRelIso04_all                              -> shadow selection, for the yield comparison
        // The isolation enters the pair cuts (iso < 0.25, and iso < 0.15 for the 2024+ low-pT tight muons).
        // Non-sync: no >= 2 valid-muon precheck; extra-muon veto on miniPFRelIso_all (independent of the FSR
        // isolation). Sync keeps the original definitions (bare isolation, "more than 2 valid muons" veto).
        // ------------------------------------------------------------------------------------------------
        // 2024+: a selected muon below 30 GeV (FSR-dressed pT) must be tight ID with iso < 0.15
        const bool use_low_pt_tight_muons = (year == "2024" || year == "2025" || year == "2026");
        const std::vector<float> mu_iso_bare(Muon_pfRelIso04_all, Muon_pfRelIso04_all + nMuon);
        auto isValidMuon = [&](int i, const std::vector<float> &iso) {
            if (!ifSync)
                return mu_pt_fsr[i] > 10 && fabs(Muon_eta[i]) < 2.4 && Muon_isGlobal[i] &&
                       iso[i] < 0.25 && Muon_looseId[i];
            return Muon_bsConstrainedPt[i] > 20 && Muon_isGlobal[i] && Muon_mediumId[i] &&
                   iso[i] < 0.25 && fabs(Muon_eta[i]) < 2.4;
        };
        struct MuonSelection {
            int n_valid = 0;     // valid muons with the selection's isolation (>= 2 precheck, sync only)
            int mu1 = INT_NULL_VALUE;
            int mu2 = INT_NULL_VALUE;
            bool two = false;    // a pair was found
            bool extra = false;  // extra-muon veto fires
        };
        // Pair selection, ranking and mu1/mu2 ordering use the FSR-dressed pT
        auto selectMuons = [&](const std::vector<float> &iso) {
            MuonSelection sel;
            for (int i = 0; i < nMuon; i++)
                if (isValidMuon(i, iso))
                    sel.n_valid++;
            if (ifSync && sel.n_valid < 2)
                return sel;
            float best_pair_pt_sum = -1.0;
            for (int muon_index_1 = 0; muon_index_1 < nMuon; muon_index_1++) {
                if (!(Muon_isGlobal[muon_index_1] &&
                      mu_pt_fsr[muon_index_1] > 20. &&
                      Muon_mediumId[muon_index_1] &&
                      fabs(Muon_eta[muon_index_1]) < 2.4 &&
                      iso[muon_index_1] < 0.25))
                    continue;
                if (use_low_pt_tight_muons && mu_pt_fsr[muon_index_1] < 30. &&
                    !(Muon_tightId[muon_index_1] && iso[muon_index_1] < 0.15))
                    continue;
                for (int muon_index_2 = muon_index_1 + 1; muon_index_2 < nMuon; muon_index_2++) {
                    if (!(Muon_isGlobal[muon_index_2] &&
                          Muon_charge[muon_index_1] * Muon_charge[muon_index_2] == -1 &&
                          mu_pt_fsr[muon_index_2] > 20. &&
                          Muon_mediumId[muon_index_2] &&
                          fabs(Muon_eta[muon_index_2]) < 2.4 &&
                          iso[muon_index_2] < 0.25))
                        continue;
                    if (use_low_pt_tight_muons && mu_pt_fsr[muon_index_2] < 30. &&
                        !(Muon_tightId[muon_index_2] && iso[muon_index_2] < 0.15))
                        continue;
                    // At least one muon above the trigger threshold (bare corrected pT)
                    if (!(mu_pt_corr[muon_index_1] > muon_pt_cut.at(yearst) ||
                          mu_pt_corr[muon_index_2] > muon_pt_cut.at(yearst)))
                        continue;
                    const float pair_pt_sum = mu_pt_fsr[muon_index_1] + mu_pt_fsr[muon_index_2];
                    if (pair_pt_sum > best_pair_pt_sum) {
                        best_pair_pt_sum = pair_pt_sum;
                        // Store the higher-pT muon as mu1
                        if (mu_pt_fsr[muon_index_1] >= mu_pt_fsr[muon_index_2]) {
                            sel.mu1 = muon_index_1;
                            sel.mu2 = muon_index_2;
                        } else {
                            sel.mu1 = muon_index_2;
                            sel.mu2 = muon_index_1;
                        }
                        sel.two = true;
                    }
                }
            }
            if (!sel.two)
                return sel;
            if (ifSync) {
                // Sync keeps the original definition (identical isolations there): more than 2 valid muons
                int n_valid_bare = 0;
                for (int i = 0; i < nMuon; i++)
                    if (isValidMuon(i, mu_iso_bare))
                        n_valid_bare++;
                sel.extra = n_valid_bare > 2;
            } else {
                // Any muon other than the selected pair passing the veto definition (miniPFRelIso_all, so the
                // same for both isolation definitions)
                for (int i = 0; i < nMuon; i++)
                    if (i != sel.mu1 && i != sel.mu2 && mu_pt_fsr[i] > 10 && fabs(Muon_eta[i]) < 2.4 &&
                        (Muon_isGlobal[i] || Muon_isTracker[i]) && Muon_mediumId[i] &&
                        Muon_miniPFRelIso_all[i] < 0.4)
                        sel.extra = true;
            }
            return sel;
        };

        // Extra-electron veto (does not depend on the muon isolation)
        auto isVetoElectron = [&](int i) {
            if (!ifSync) {
                const float abs_eta_sc = fabs(Electron_eta[i] + Electron_deltaEtaSC[i]);
                return Electron_pt[i] > 10.0 && fabs(Electron_eta[i]) < 2.5 &&
                       Electron_miniPFRelIso_all[i] < 0.4 && Electron_mvaIso_WP80[i] &&
                       (abs_eta_sc < 1.4442 || abs_eta_sc > 1.566);
            }
            return !(fabs(Electron_eta[i]) > 2.5 || Electron_pt[i] < 20.0 || !Electron_mvaIso_WP90[i]);
        };
        bool has_extra_electron = false;
        for (int i = 0; i < nElectron; i++)
            if (isVetoElectron(i))
                has_extra_electron = true;

        // Trigger matching uses the bare corrected muon pT (the trigger fires on the muon track)
        struct TrigMatch {
            bool mu1 = false;
            bool mu2 = false;
            int index = INT_NULL_VALUE;  // 1 or 2: last muon matched in the trigger-object loop
        };
        // No ID/isolation requirement here: the 2024+ tight requirement is in the pair selection
        auto trigMatch = [&](int imu1, int imu2) {
            TrigMatch tm;
            for (int trigger_index = 0; trigger_index < nTrigObj; trigger_index++) {
                const ULong64_t filter_bits = triggerObjectFilterBits(trigger_index);
                if (TrigObj_id[trigger_index] != 13 || !(filter_bits & 8))
                    continue;
                if (!tm.mu1) {
                    const float dR_TrigObj = DeltaR(Muon_eta[imu1], Muon_phi[imu1],
                                                    TrigObj_eta[trigger_index], TrigObj_phi[trigger_index]);
                    if (dR_TrigObj < 0.1 && mu_pt_corr[imu1] > muon_pt_cut.at(yearst)) {
                        tm.index = 1;
                        tm.mu1 = true;
                    }
                }
                if (!tm.mu2) {
                    const float dR_TrigObj = DeltaR(Muon_eta[imu2], Muon_phi[imu2],
                                                    TrigObj_eta[trigger_index], TrigObj_phi[trigger_index]);
                    if (mu_pt_corr[imu2] > muon_pt_cut.at(yearst) && dR_TrigObj < 0.1) {
                        tm.index = 2;
                        tm.mu2 = true;
                    }
                }
            }
            return tm;
        };

        // Analyzer mass window on the FSR-dressed dimuon mass (non-sync definition, as applied further down)
        auto inMassWindow = [&](float m) {
            if ((include_Z && include_H) || (!include_Z && !include_H))
                return m >= 50 && m <= 180;
            if (include_Z)
                return m >= 76 && m <= 106;
            return m >= 100 && m <= 180;
        };
        auto pairMasses = [&](int imu1, int imu2) {  // {FSR-dressed, bare (noFSR)} mass
            const ROOT::Math::PtEtaPhiMVector b1(mu_pt_corr[imu1], Muon_eta[imu1], Muon_phi[imu1], MUON_MASS);
            const ROOT::Math::PtEtaPhiMVector b2(mu_pt_corr[imu2], Muon_eta[imu2], Muon_phi[imu2], MUON_MASS);
            return std::make_pair(float((mu_p4_fsr[imu1] + mu_p4_fsr[imu2]).M()), float((b1 + b2).M()));
        };

        const MuonSelection sel_fsr = selectMuons(mu_iso_sel);
        const MuonSelection sel_bare = selectMuons(mu_iso_bare);
        auto passesSelection = [&](const MuonSelection &sel) {
            if (!sel.two || sel.extra || has_extra_electron)
                return false;
            const TrigMatch tm = trigMatch(sel.mu1, sel.mu2);
            return (tm.mu1 || tm.mu2) && inMassWindow(pairMasses(sel.mu1, sel.mu2).first);
        };
        const bool pass_sel_fsr = passesSelection(sel_fsr);
        const bool pass_sel_bare = passesSelection(sel_bare);
        t_pass_bareIso = pass_sel_bare;
        t_bareIso_samePair = pass_sel_bare && sel_bare.mu1 == sel_fsr.mu1 && sel_bare.mu2 == sel_fsr.mu2;

        // Yield counter at the analyzer stage (muon selection + vetoes + trigger match + mass window):
        // bin 1 pass both, bin 2 FSR isolation only, bin 3 bare isolation only. Weighted genWeight*puWeight (MC).
        // Data blinding: an event is counted only if its pair's FSR and noFSR masses are outside 120-130 GeV.
        if (!ifSync && (pass_sel_fsr || pass_sel_bare)) {
            auto blinded = [&](const MuonSelection &sel) {
                const auto m = pairMasses(sel.mu1, sel.mu2);
                return (m.first > 120 && m.first < 130) || (m.second > 120 && m.second < 130);
            };
            const bool skip = is_data && ((pass_sel_fsr && blinded(sel_fsr)) || (pass_sel_bare && blinded(sel_bare)));
            if (!skip) {
                const double w = is_data ? 1.0 : double(genWeight) * puWeight;
                const int bin = (pass_sel_fsr && pass_sel_bare) ? 1 : (pass_sel_fsr ? 2 : 3);
                h_isoFSRvsBare->Fill(bin - 0.5, w);
            }
        }

        n_valid_muons = sel_fsr.n_valid;
        if (ifSync && n_valid_muons < 2) {
            continue;
        }
        index_mu1 = sel_fsr.mu1;
        index_mu2 = sel_fsr.mu2;
        two_valid_muons = sel_fsr.two;
        //std::cout << "Checking 2 valid muons" << std::endl; 
        if(!two_valid_muons){
            continue;
        }
        h_nTwoMuons->Fill(0.5);

        // Extra-muon veto (see selectMuons)
        if(sel_fsr.extra){
            continue;
        }

        h_nNoExtraMuon->Fill(0.5);


        for (int i = 0; i < nElectron; i++) {
            if (!isVetoElectron(i)) {
                continue;
            }
            // t_El_genPartIdx->push_back(Electron_genPartIdx[i]);
            // t_El_genPartFlav->push_back(Electron_genPartFlav[i]);
            t_El_charge->push_back(Electron_charge[i]);
            t_El_pt->push_back(Electron_pt[i]);
            t_El_phi->push_back(Electron_phi[i]);
            t_El_eta->push_back(Electron_eta[i]);
            t_El_mass->push_back(Electron_mass[i]);
            t_El_cutBased->push_back(Electron_cutBased[i]);
            t_El_tightCharge->push_back(Electron_tightCharge[i]);
            t_El_cutBased_HEEP->push_back(Electron_cutBased_HEEP[i]);
            t_El_isPFcand->push_back(Electron_isPFcand[i]);
            t_El_pfRelIso03_all->push_back(Electron_pfRelIso03_all[i]);
            t_El_pfRelIso03_chg->push_back(Electron_pfRelIso03_chg[i]);
            t_El_miniPFRelIso_all->push_back(Electron_miniPFRelIso_all[i]);
            t_El_miniPFRelIso_chg->push_back(Electron_miniPFRelIso_chg[i]);
            t_El_dxy->push_back(Electron_dxy[i]);
            t_El_dxyErr->push_back(Electron_dxyErr[i]);
            t_El_dz->push_back(Electron_dz[i]);
            t_El_dzErr->push_back(Electron_dzErr[i]);
            t_El_sip3d->push_back(Electron_sip3d[i]);
            t_Electron_mvaFall17Iso->push_back(Electron_mvaIso[i]);
            t_Electron_mvaFall17Iso_WP80->push_back(Electron_mvaIso_WP80[i]);
            t_Electron_mvaFall17Iso_WP90->push_back(Electron_mvaIso_WP90[i]);
            // t_Electron_mvaFall17Iso_WPL->push_back(Electron_mvaFall17V2Iso_WPL[i]);
            t_Electron_mvaFall17noIso->push_back(Electron_mvaNoIso[i]);
            t_Electron_mvaFall17noIso_WP80->push_back(
                Electron_mvaNoIso_WP80[i]);
            t_Electron_mvaFall17noIso_WP90->push_back(
                Electron_mvaNoIso_WP90[i]);
            // t_Electron_mvaFall17noIso_WPL->push_back(Electron_mvaFall17V2noIso_WPL[i]);
        }

        if (t_El_pt->size() > 0){
            continue;
        }

        h_nNoExtraElectron->Fill(0.5);
    
        const TrigMatch tm_fsr = trigMatch(index_mu1, index_mu2);
        const bool trig_match_mu1 = tm_fsr.mu1;
        const bool trig_match_mu2 = tm_fsr.mu2;
        if (tm_fsr.mu1 || tm_fsr.mu2)
            t_index_trigm_mu = tm_fsr.index;
        trig_match = trig_match_mu1 || trig_match_mu2;

        //std::cout << "Checking trig match" << std::endl; 
        if (!trig_match) {
            if(!ifSync){
                continue;
            }
            else{
                t_pass_muon_trigger_match = false;
            }
        }
        else if (ifSync) {
            t_pass_muon_trigger_match = true;
        }

        h_nTriggerMatch->Fill(0.5);



        t_run = run;
        t_luminosityBlock = luminosityBlock;
        t_event = event;
        // std::cout<<jentry<<" : "<<t_event<<"-------------------\n";
        int t_index_mu1 = INT_NULL_VALUE;
        int t_index_mu2 = INT_NULL_VALUE;
        int t_index = 0;
        for (int i = 0; i < nMuon; i++) {
            // if(fabs(Muon_eta[i])<2.4 && Muon_mediumId[i] &&
            // Muon_pfRelIso04_all[i] < 0.25){
            if (!(fabs(Muon_eta[i]) < 2.4 && Muon_mediumId[i])) {
                continue;
            }
            
            bool this_muon_trig_matched = false;

            if (i == index_mu1) {
                t_index_mu1 = t_index;
                this_muon_trig_matched = trig_match_mu1;
            }
            else if (i == index_mu2) {
                t_index_mu2 = t_index;
                this_muon_trig_matched = trig_match_mu2;
            }

            t_Mu_charge->push_back(Muon_charge[i]);
            t_Mu_pt->push_back(Muon_pt[i]);
            t_Mu_ptErr->push_back(Muon_ptErr[i]);
            t_Mu_bsConstrainedPt->push_back(mu_pt_fsr[i]);
            t_Mu_bsConstrainedPt_noFSR->push_back(mu_pt_corr[i]);
            t_Mu_bsConstrainedPtErr->push_back(mu_ptErr_corr[i]);
            t_Mu_bsConstrainedPt_nanoAOD->push_back(Muon_bsConstrainedPt[i]);
            t_Mu_bsConstrainedPtErr_nanoAOD->push_back(Muon_bsConstrainedPtErr[i]);
            t_Mu_phi->push_back(Muon_phi[i]);
            t_Mu_eta->push_back(Muon_eta[i]);
            t_Mu_mass->push_back(MUON_MASS); // Muon_mass[i]);
            t_Mu_dxy->push_back(Muon_dxy[i]);
            t_Mu_dxyErr->push_back(Muon_dxyErr[i]);
            t_Mu_dz->push_back(Muon_dz[i]);
            t_Mu_dzErr->push_back(Muon_dzErr[i]);
            t_Mu_sip3d->push_back(Muon_sip3d[i]);
            t_Mu_pfRelIso03_all->push_back(Muon_pfRelIso03_all[i]);
            t_Mu_pfRelIso03_chg->push_back(Muon_pfRelIso03_chg[i]);
            t_Mu_pfRelIso04_all->push_back(Muon_pfRelIso04_all[i]);
            t_Mu_miniPFRelIso_all->push_back(Muon_miniPFRelIso_all[i]);
            t_Mu_miniPFRelIso_chg->push_back(Muon_miniPFRelIso_chg[i]);
            t_Mu_tightCharge->push_back(Muon_tightCharge[i]);
            t_Mu_isPFcand->push_back(Muon_isPFcand[i]);
            // t_Mu_isglobal->push_back(Muon_isglobal[i]);
            // t_Mu_istracker->push_back(Muon_istracker[i]);
            t_Mu_looseId->push_back(Muon_looseId[i]);
            t_Mu_mediumId->push_back(Muon_mediumId[i]);
            t_Mu_softId->push_back(Muon_softId[i]);
            t_Mu_tightId->push_back(Muon_tightId[i]);
            t_Mu_nStations->push_back(Muon_nStations[i]);
            t_Mu_nTrackerLayers->push_back(Muon_nTrackerLayers[i]);
            t_index++;

            if (is_data) {
                continue;
            }

            // Muon POG efficiencies/SFs are measured vs the bare muon pT
            const bool use_tight_offline = !ifSync && use_low_pt_tight_muons &&
                                           (i == index_mu1 || i == index_mu2) && mu_pt_fsr[i] < 30.;
            const bool use_tight_trigger = use_tight_offline;
            t_Mu_EffTRIG_DATA->push_back(corrector.give_eff(
                "Muon_eff_DATAeff_TRIG",
                mu_pt_corr[i], Muon_eta[i], use_tight_trigger));

            t_Mu_EffTRIG_DATA_up->push_back(corrector.give_eff(
                "Muon_eff_DATAeff_TRIG_up",
                mu_pt_corr[i], Muon_eta[i], use_tight_trigger));

            t_Mu_EffTRIG_DATA_down->push_back(corrector.give_eff(
                "Muon_eff_DATAeff_TRIG_down",
                mu_pt_corr[i], Muon_eta[i], use_tight_trigger));


            t_Mu_EffTRIG_MC->push_back(corrector.give_eff(
                "Muon_eff_MCeff_TRIG",
                mu_pt_corr[i], Muon_eta[i], use_tight_trigger));

            t_Mu_EffTRIG_MC_up->push_back(corrector.give_eff(
                "Muon_eff_MCeff_TRIG_up",
                mu_pt_corr[i], Muon_eta[i], use_tight_trigger));

            t_Mu_EffTRIG_MC_down->push_back(corrector.give_eff(
                "Muon_eff_MCeff_TRIG_down",
                mu_pt_corr[i], Muon_eta[i], use_tight_trigger));



            t_Mu_EffSF_ID->push_back(corrector.give_eff("Muon_eff_SF_ID", mu_pt_corr[i], Muon_eta[i], use_tight_offline));
            t_Mu_EffSF_ID_up->push_back(corrector.give_eff("Muon_eff_SF_ID_up", mu_pt_corr[i], Muon_eta[i], use_tight_offline));
            t_Mu_EffSF_ID_down->push_back(corrector.give_eff("Muon_eff_SF_ID_down", mu_pt_corr[i], Muon_eta[i], use_tight_offline));

            
            t_Mu_EffSF_ISO->push_back(corrector.give_eff("Muon_eff_SF_ISO", mu_pt_corr[i], Muon_eta[i], use_tight_offline));
            t_Mu_EffSF_ISO_up->push_back(corrector.give_eff("Muon_eff_SF_ISO_up", mu_pt_corr[i], Muon_eta[i], use_tight_offline));
            t_Mu_EffSF_ISO_down->push_back(corrector.give_eff("Muon_eff_SF_ISO_down", mu_pt_corr[i], Muon_eta[i], use_tight_offline));
        }


        t_mu1 = t_index_mu1;
        t_mu2 = t_index_mu2;
        if (t_index_trigm_mu == 1)
            t_index_trigm_mu = t_mu1;
        else if (t_index_trigm_mu == 2)
            t_index_trigm_mu = t_mu2;

        // TLorentzVector dimu, mu1, mu2;
        ROOT::Math::PtEtaPhiMVector dimu;
        ROOT::Math::PtEtaPhiMVector mu1((Muon_pt)[index_mu1],
                                        (Muon_eta)[index_mu1],
                                        (Muon_phi)[index_mu1], MUON_MASS);
        ROOT::Math::PtEtaPhiMVector mu2((Muon_pt)[index_mu2],
                                        (Muon_eta)[index_mu2],
                                        (Muon_phi)[index_mu2], MUON_MASS);

        ROOT::Math::PtEtaPhiMVector dimuBSC;
        ROOT::Math::PtEtaPhiMVector mu1BSC((mu_pt_corr)[index_mu1],
                                        (Muon_eta)[index_mu1],
                                        (Muon_phi)[index_mu1], MUON_MASS);
        ROOT::Math::PtEtaPhiMVector mu2BSC((mu_pt_corr)[index_mu2],
                                        (Muon_eta)[index_mu2],
                                        (Muon_phi)[index_mu2], MUON_MASS);

        ROOT::Math::PtEtaPhiMVector dimuBSC_nanoAOD;
        ROOT::Math::PtEtaPhiMVector mu1BSC_nanoAOD((Muon_bsConstrainedPt)[index_mu1],
                                        (Muon_eta)[index_mu1],
                                        (Muon_phi)[index_mu1], MUON_MASS);
        ROOT::Math::PtEtaPhiMVector mu2BSC_nanoAOD((Muon_bsConstrainedPt)[index_mu2],
                                        (Muon_eta)[index_mu2],
                                        (Muon_phi)[index_mu2], MUON_MASS);
        // mu1.SetPtEtaPhiM((mu_pt_corr)[index_mu1], (Muon_eta)[index_mu1],
        //(Muon_phi)[index_mu1], MUON_MASS);
        // mu2.SetPtEtaPhiM((mu_pt_corr)[index_mu2], (Muon_eta)[index_mu2],
        //(Muon_phi)[index_mu2], MUON_MASS);
        dimu = mu1 + mu2;
        dimuBSC = mu1BSC + mu2BSC;  // bare (no FSR recovery)
        dimuBSC_nanoAOD = mu1BSC_nanoAOD + mu2BSC_nanoAOD;
        t_diMuon_pt = dimu.Pt();
        t_diMuon_mass = dimu.M();

        t_diMuon_bsConstrainedPt_noFSR = dimuBSC.Pt();
        t_diMuon_bsConstrainedMass_noFSR = dimuBSC.M();

        t_diMuon_bsConstrainedPt_nanoAOD = dimuBSC_nanoAOD.Pt();
        t_diMuon_bsConstrainedMass_nanoAOD = dimuBSC_nanoAOD.M();

        // Baseline dimuon: FSR-dressed (beamspot-constrained, corrected) muons
        const ROOT::Math::PtEtaPhiMVector &mu1BSC_FSR = mu_p4_fsr[index_mu1];
        const ROOT::Math::PtEtaPhiMVector &mu2BSC_FSR = mu_p4_fsr[index_mu2];
        const ROOT::Math::PtEtaPhiMVector dimuBSC_FSR = mu1BSC_FSR + mu2BSC_FSR;
        t_diMuon_bsConstrainedPt = dimuBSC_FSR.Pt();
        t_diMuon_bsConstrainedMass = dimuBSC_FSR.M();
        t_diMuon_eta = dimuBSC_FSR.Eta();
        t_diMuon_phi = dimuBSC_FSR.Phi();

        t_mu1_bsConstrainedPt = mu1BSC_FSR.Pt();
        t_mu1_bsConstrainedEta = mu1BSC_FSR.Eta();
        t_mu1_bsConstrainedPhi = mu1BSC_FSR.Phi();
        t_mu1_bsConstrainedMass = mu1BSC_FSR.M();
        t_mu2_bsConstrainedPt = mu2BSC_FSR.Pt();
        t_mu2_bsConstrainedEta = mu2BSC_FSR.Eta();
        t_mu2_bsConstrainedPhi = mu2BSC_FSR.Phi();
        t_mu2_bsConstrainedMass = mu2BSC_FSR.M();

        const int mu1_fsr_idx = mu_fsr_idx[index_mu1];
        const int mu2_fsr_idx = mu_fsr_idx[index_mu2];
        t_mu1_hasFSR = mu1_fsr_idx >= 0;
        t_mu2_hasFSR = mu2_fsr_idx >= 0;
        t_diMuon_nFSR = int(t_mu1_hasFSR) + int(t_mu2_hasFSR);
        if (t_mu1_hasFSR) {
            t_mu1_fsrPhoton_pt = FsrPhoton_pt[mu1_fsr_idx];
            t_mu1_fsrPhoton_dR = fsr_dR[mu1_fsr_idx];
        }
        if (t_mu2_hasFSR) {
            t_mu2_fsrPhoton_pt = FsrPhoton_pt[mu2_fsr_idx];
            t_mu2_fsrPhoton_dR = fsr_dR[mu2_fsr_idx];
        }

        // FSR-subtracted isolation (definition at mu_iso_fsr); this is what the selection cuts on outside sync mode
        t_mu1_pfRelIso04_all_FSR = mu_iso_fsr[index_mu1];
        t_mu2_pfRelIso04_all_FSR = mu_iso_fsr[index_mu2];
        t_mu1_pfRelIso04_all = Muon_pfRelIso04_all[index_mu1];
        t_mu2_pfRelIso04_all = Muon_pfRelIso04_all[index_mu2];

        //std::cout << "looking at diMuon mass" << std::endl;
        // Mass window on the FSR-dressed dimuon mass (sync mode keeps the NanoAOD mass)
        if(!ifSync){
            if ((include_Z && include_H) || (!include_Z && !include_H)){
                if (t_diMuon_bsConstrainedMass < 50 || t_diMuon_bsConstrainedMass > 180){
                    continue;
                }    
            }
            else if (include_Z){
                if(t_diMuon_bsConstrainedMass < 76 || t_diMuon_bsConstrainedMass > 106){
                    continue;
                }
            }
            else{
                //in Higgs region
                if(t_diMuon_bsConstrainedMass < 100 || t_diMuon_bsConstrainedMass > 180){
                    continue;
                }
            }
        }
        else{
            if(!is_data){
                if(t_diMuon_bsConstrainedMass_nanoAOD < 50 || t_diMuon_bsConstrainedMass_nanoAOD > 200){
                    continue;
                }
            }
            else{ //data blinding
                if(t_diMuon_bsConstrainedMass_nanoAOD < 50 || t_diMuon_bsConstrainedMass_nanoAOD > 200){
                    continue;
                }
                if(t_diMuon_bsConstrainedMass_nanoAOD > 115.0 && t_diMuon_bsConstrainedMass_nanoAOD < 135.0){
                    continue;
                }
            }
        }

        // Data blinding 
        if (is_data && t_diMuon_bsConstrainedMass >= 120.0 && t_diMuon_bsConstrainedMass <= 130.0) {
            continue;
        }

        h_nInMassRegion->Fill(0.5);

        t_nSoftActivityJet = nSoftActivityJet;
        t_SoftActivityJetNjets10 = SoftActivityJetNjets10;
        t_SoftActivityJetNjets2 = SoftActivityJetNjets2;
        t_SoftActivityJetNjets5 = SoftActivityJetNjets5;
        t_SoftActivityJetHT = SoftActivityJetHT;
        t_SoftActivityJetHT10 = SoftActivityJetHT10;
        t_SoftActivityJetHT2 = SoftActivityJetHT2;
        t_SoftActivityJetHT5 = SoftActivityJetHT5;


        /*if(t_diMuon_bsConstrainedMass < 80 || t_diMuon_bsConstrainedMass > 180){
            continue; //not in signal + Z range
        }*/
      


        std::unique_ptr<JecApplication::Applier> data_jec_applier;
        const JecApplication::Applier *jet_applier = mc_jec_applier.get();
        if (is_data) {
            data_jec_applier = std::make_unique<JecApplication::Applier>(
                JecApplication::Applier::DataAK4(jec_config, jec_year, jec_data_era,
                                                 false,
                                                 static_cast<double>(run)));
            jet_applier = data_jec_applier.get();
        }
        
        //std::cout << "There are " << nJet << " jets in event " << jentry << std::endl;
        


        int leadJet_idx = INT_NULL_VALUE;
        int subleadJet_idx = INT_NULL_VALUE;

        float leadJet_pt = FLOAT_NULL_VALUE; 
        float subleadJet_pt = FLOAT_NULL_VALUE;
        
        bool veto_event_jvm = false;
        
        for (int j = 0; j < nJet; j++) {
            h_nJets->Fill(0.5);
            //std::cout << "looking at jet " << j << std::endl;

            JecApplication::JesInputs jesIn{Jet_pt[j],
                                            Jet_eta[j],
                                            Jet_phi[j],
                                            Jet_area[j],
                                            Rho_fixedGridRhoFastjetAll,
                                            Jet_rawFactor[j]};
            float jec_correction = jet_applier->jesFactorNominal(jesIn);
            float corrected_jet_pt_after_jes = Jet_pt[j] * jec_correction;
            float corrected_jet_mass = Jet_mass[j] * jec_correction;
            float corrected_jet_pt = corrected_jet_pt_after_jes;

            std::map<std::string, double> shifted_jes_pts;
            std::map<std::string, double> shifted_jer_pts;
            std::map<std::string, double> shifted_jes_masses;
            std::map<std::string, double> shifted_jer_masses;


            for (const auto &syst_name : jet_jer_syst_names) {
                for (const auto &direction : jer_directions) {
                    const std::string branch_name =
                        JetPtJerSystBranchName(syst_name, direction);

                    shifted_jer_pts[branch_name] = corrected_jet_pt_after_jes;

                    const std::string mass_branch_name =
                        JetMassJerSystBranchName(syst_name, direction);

                    shifted_jer_masses[mass_branch_name] = corrected_jet_mass;
                }
            }

            auto shifted_jet_scale = [&](const std::string &uncertainty_name,
                                       const std::string &direction) {
                if (is_data) {
                    return 1.0;
                }

                if (!JecSystAppliesToYear(uncertainty_name, yearst)) {
                    return 1.0;
                }

                auto uncertainty = jes_uncertainties.find(uncertainty_name);

                if (uncertainty == jes_uncertainties.end()) {
                    throw std::runtime_error(
                        "ERROR: JES uncertainty not found: " + uncertainty_name +
                        ". Check that this name exists in the reduced JES uncertainty set.");
                }

                return JecApplication::Applier::jesComponentSyst(
                    uncertainty->second,
                    direction,
                    Jet_eta[j],
                    corrected_jet_pt_after_jes,
                    false);
            };


            for (const auto &syst_name : jet_jes_syst_names) {
                for (const auto &direction : jes_directions) {
                    const std::string branch_name =
                        JetPtJesSystBranchName(syst_name, direction);

                    const double jes_shift = shifted_jet_scale(syst_name, direction);
                    shifted_jes_pts[branch_name] =
                        corrected_jet_pt_after_jes * jes_shift;

                    const std::string mass_branch_name =
                        JetMassJesSystBranchName(syst_name, direction);
                    shifted_jes_masses[mass_branch_name] =
                        corrected_jet_mass * jes_shift;
                }
            }
        
            if (!is_data) {


                JecApplication::JerInputs jer_inputs{};
                jer_inputs.event = event;
                jer_inputs.rho = Rho_fixedGridRhoFastjetAll;
                jer_inputs.maxDr = 0.2;

                double bestGenJetDR = jer_inputs.maxDr;
                int bestGenJet = -1;

                for (int genJetIndex = 0; genJetIndex < nGenJet; ++genJetIndex) {
                    const double dR =
                        DeltaR(Jet_eta[j], Jet_phi[j],
                               GenJet_eta[genJetIndex],
                               GenJet_phi[genJetIndex]);

                    if (dR < bestGenJetDR) {
                        bestGenJetDR = dR;
                        bestGenJet = genJetIndex;
                    }
                }

                if (bestGenJet >= 0) {
                    jer_inputs.hasGen = true;
                    jer_inputs.genPt = GenJet_pt[bestGenJet];
                    jer_inputs.genEta = GenJet_eta[bestGenJet];
                    jer_inputs.genPhi = GenJet_phi[bestGenJet];
                }

                JecApplication::SystematicOptions systJerNom{};
                systJerNom.jerVar = "nom";

                auto nominal_jer_factor = [&](double pt_after_jes) {
                    JecApplication::JesInputs jet_after_jes{
                        pt_after_jes,
                        Jet_eta[j],
                        Jet_phi[j],
                        Jet_area[j],
                        Rho_fixedGridRhoFastjetAll,
                        0.0
                    };

                    return jet_applier->jerFactor(jet_after_jes,
                                                  jer_inputs,
                                                  systJerNom);
                };

                const double jer_correction =
                    nominal_jer_factor(corrected_jet_pt_after_jes);

                const double nominal_pt_after_jer =
                    corrected_jet_pt_after_jes * jer_correction;


                for (const auto &syst_name : jet_jer_syst_names) {
                    for (const auto &direction : jer_directions) {
                        const std::string branch_name =
                            JetPtJerSystBranchName(syst_name, direction);

                        shifted_jer_pts[branch_name] = nominal_pt_after_jer;

                        const std::string mass_branch_name =
                            JetMassJerSystBranchName(syst_name, direction);
                        shifted_jer_masses[mass_branch_name] =
                            corrected_jet_mass * jer_correction;

                        if (!JecSystAppliesToYear(syst_name, yearst)) {
                            continue;
                        }

                        auto uncertainty = jer_uncertainty.find(syst_name);

                        if (uncertainty == jer_uncertainty.end()) {
                            throw std::runtime_error(
                                "ERROR: JER uncertainty not found: " +
                                syst_name +
                                " for year " + yearst);
                        }

                        const JecConfigReader::JerBin &jer_region = uncertainty->second;

                        JecApplication::SystematicOptions systJer{};
                        systJer.jerVar = ToLower(direction);  // "Up" -> "up", "Down" -> "down"
                        systJer.jerRegion = jer_region;

                        JecApplication::JesInputs jet_after_jes{
                            corrected_jet_pt_after_jes,
                            Jet_eta[j],
                            Jet_phi[j],
                            Jet_area[j],
                            Rho_fixedGridRhoFastjetAll,
                            0.0
                        };

                        const double shifted_jer_factor =
                            jet_applier->jerFactor(jet_after_jes,
                                                    jer_inputs,
                                                    systJer);

                        shifted_jer_pts[branch_name] =
                            corrected_jet_pt_after_jes * shifted_jer_factor;
                        shifted_jer_masses[mass_branch_name] =
                            corrected_jet_mass * shifted_jer_factor;
                    }
                }

                corrected_jet_pt *= jer_correction;
                corrected_jet_mass *= jer_correction;

                for (auto &entry : shifted_jes_pts) {
                    double &shifted_pt = entry.second;
                    const double shifted_jer_factor = nominal_jer_factor(shifted_pt);
                    shifted_pt *= shifted_jer_factor;

                    const std::string mass_branch_name =
                        "t_Jet_mass_" + entry.first.substr(std::string("t_Jet_pt_").size());
                    shifted_jes_masses.at(mass_branch_name) *= shifted_jer_factor;
                }
            }
            
            if (passesJetIdTightLepVeto(j) &&
                jvm_checker.checkJetInVetoRegion(Jet_eta[j], Jet_phi[j], corrected_jet_pt,
                    Jet_jetId[j], Jet_chEmEF[j], Jet_neEmEF[j])) {
                if (ifVetoJet)
                    continue;  // drop this jet only: not in t_Jet_*, the b-tag counts or the VBF pair
                veto_event_jvm = true;  // ifVetoJet = F: veto the whole event
                break;
            }



            if (!isValidJet(j, corrected_jet_pt)) {
                //std::cout << "Jet " << j << " invalid" << std::endl;
                continue;
            }
            h_nValidJets->Fill(0.5);
            //std::cout << "Valid jet" << std::endl;
            // if (!(Jet_pt[j] > 25. && fabs(Jet_eta[j]) < 4.7 &&
            // Jet_jetId[j] >= 2 [> && Jet_puId[j]>=1 <])) {
            // continue;
            //}
            //
            
            
            // Jet cleaning (Run 2 strategy): remove jets within dR < 0.4 of either selected muon
            // or of either muon's chosen FSR photon
            double dR1 = DeltaR(Muon_eta[index_mu1], Muon_phi[index_mu1],
                                Jet_eta[j], Jet_phi[j]);
            double dR2 = DeltaR(Muon_eta[index_mu2], Muon_phi[index_mu2],
                                Jet_eta[j], Jet_phi[j]);
            const double dR_fsr1 = mu1_fsr_idx >= 0 ? DeltaR(FsrPhoton_eta[mu1_fsr_idx], FsrPhoton_phi[mu1_fsr_idx],
                                                             Jet_eta[j], Jet_phi[j]) : 999.;
            const double dR_fsr2 = mu2_fsr_idx >= 0 ? DeltaR(FsrPhoton_eta[mu2_fsr_idx], FsrPhoton_phi[mu2_fsr_idx],
                                                             Jet_eta[j], Jet_phi[j]) : 999.;
            if (dR1 < 0.4 || dR2 < 0.4 || dR_fsr1 < 0.4 || dR_fsr2 < 0.4) {
                //std::cout << "Jet " << j << " not well seperated" << std::endl;
                continue;
            }
            h_nValidSeperatedJets->Fill(0.5);

            /*if((Jet_chEmEF[j] + Jet_neEmEF[j]) > 0.9){
                std::cout << "Vetoing jet with total Em Frac: " << (Jet_chEmEF[j] + Jet_neEmEF[j]) << std::endl;
                continue;
            }*/
            //std::cout << "Jet pass dR and EmEF" << std::endl;
            //if (jvm_checker.checkJetInVetoRegion(
                    //Jet_eta[j], Jet_phi[j], corrected_jet_pt, Jet_jetId[j],
                    //Jet_chEmEF[j], Jet_neEmEF[j])) {
                //// std::cout << "Jet " << j << " vetoed" << std::endl;
                //continue;
            //}



            

            //std::cout << "Jet pass jetVeto" << std::endl;
            int stored_jet_idx = t_nJet;

            if (corrected_jet_pt > leadJet_pt) {
                subleadJet_pt = leadJet_pt;
                subleadJet_idx = leadJet_idx;

                leadJet_pt = corrected_jet_pt;
                leadJet_idx = stored_jet_idx;
            }
            else if (corrected_jet_pt > subleadJet_pt) {
                subleadJet_pt = corrected_jet_pt;
                subleadJet_idx = stored_jet_idx;
            }

            t_nJet++;
            t_Jet_area->push_back(Jet_area[j]);
            // t_Jet_btagCMVA->push_back(Jet_btagCMVA[j]);
            // t_Jet_btagCSVV2->push_back(Jet_btagCSVV2[j]);
            t_Jet_btagDeepB->push_back(Jet_btagDeepFlavB[j]);
            t_Jet_btagDeepFlavQG->push_back(Jet_btagDeepFlavQG[j]);
            t_Jet_btagPNetB->push_back(Jet_btagPNetB[j]);
            t_Jet_btagPNetQvG->push_back(Jet_btagPNetQvG[j]);

            if (NANOAOD_VERSION.at(year) == "v15") {

                t_Jet_chMultiplicity->push_back(Jet_chMultiplicity[j]);
                t_Jet_neMultiplicity->push_back(Jet_neMultiplicity[j]);

                t_Jet_btagUParTAK4QvG->push_back(Jet_btagUParTAK4QvG[j]);
                t_Jet_btagUParTAK4B->push_back(Jet_btagUParTAK4B[j]);

            } else {

                t_Jet_chMultiplicity->push_back(INT_NULL_VALUE);
                t_Jet_neMultiplicity->push_back(INT_NULL_VALUE);

                t_Jet_btagUParTAK4QvG->push_back(FLOAT_NULL_VALUE);
                t_Jet_btagUParTAK4B->push_back(FLOAT_NULL_VALUE);
            }

            t_Jet_chEmEF->push_back(Jet_chEmEF[j]);
            t_Jet_chHEF->push_back(Jet_chHEF[j]);
            t_Jet_eta->push_back(Jet_eta[j]);
            t_Jet_mass->push_back(corrected_jet_mass);
            t_Jet_mass_nanoAOD->push_back(Jet_mass[j]);
            t_Jet_neEmEF->push_back(Jet_neEmEF[j]);
            t_Jet_neHEF->push_back(Jet_neHEF[j]);
            t_Jet_phi->push_back(Jet_phi[j]);
            t_Jet_pt->push_back(corrected_jet_pt);
            for (const auto &entry : shifted_jes_pts) {
                const std::string &branch_name = entry.first;
                const double shifted_pt = entry.second;

                t_Jet_pt_jes_syst.at(branch_name)->push_back(shifted_pt);
            }
            for (const auto &entry : shifted_jer_pts) {
                const std::string &branch_name = entry.first;
                const double shifted_pt = entry.second;

                t_Jet_pt_jer_syst.at(branch_name)->push_back(shifted_pt);
            }
            for (const auto &entry : shifted_jes_masses) {
                const std::string &branch_name = entry.first;
                const double shifted_mass = entry.second;

                t_Jet_mass_jes_syst.at(branch_name)->push_back(shifted_mass);
            }
            for (const auto &entry : shifted_jer_masses) {
                const std::string &branch_name = entry.first;
                const double shifted_mass = entry.second;

                t_Jet_mass_jer_syst.at(branch_name)->push_back(shifted_mass);
            }
            t_Jet_pt_nanoAOD->push_back(Jet_pt[j]);
            // t_Jet_qgl->push_back(Jet_qgl[j]);
            // t_Jet_jetId->push_back(Jet_jetId[j]);

            t_Jet_nConstituents->push_back(Jet_nConstituents[j]);
            
            t_Jet_nElectrons->push_back(Jet_nElectrons[j]);
            t_Jet_nMuons->push_back(Jet_nMuons[j]);
            // t_Jet_puId->push_back(Jet_puId[j]);

            if (NANOAOD_VERSION.at(year) == "v15"){
                if (Jet_btagUParTAK4B[j] > btagLoose_cut.at(yearst)) {
                    t_nbJet_Loose++;
                }

                if (!(Jet_btagUParTAK4B[j] > btagMedium_cut.at(yearst))) {
                    continue; // medium WP
                } // end of b-tag
            }
            else{
                if (Jet_btagPNetB[j] > btagLoose_cut.at(yearst)) {
                    t_nbJet_Loose++;
                }

                if (!(Jet_btagPNetB[j] > btagMedium_cut.at(yearst))) {
                    continue; // medium WP
                } // end of b-tag
            }
            t_nbJet++;
            t_bJet_area->push_back(Jet_area[j]);
            t_bJet_btagDeepB->push_back(Jet_btagDeepFlavB[j]);
            t_bJet_btagPNetB->push_back(Jet_btagPNetB[j]);
            t_bJet_chEmEF->push_back(Jet_chEmEF[j]);
            t_bJet_chHEF->push_back(Jet_chHEF[j]);
            t_bJet_eta->push_back(Jet_eta[j]);
            t_bJet_mass->push_back(corrected_jet_mass);
            t_bJet_neEmEF->push_back(Jet_neEmEF[j]);
            t_bJet_neHEF->push_back(Jet_neHEF[j]);
            t_bJet_phi->push_back(Jet_phi[j]);
            t_bJet_pt->push_back(corrected_jet_pt);
            // t_bJet_qgl->push_back(Jet_qgl[j]);
            t_bJet_jetId->push_back(Jet_jetId[j]);
            t_bJet_nConstituents->push_back(Jet_nConstituents[j]);
            t_bJet_nElectrons->push_back(Jet_nElectrons[j]);
            t_bJet_nMuons->push_back(Jet_nMuons[j]);
            // t_bJet_puId->push_back(Jet_puId[j]);

            if (is_data) {
                continue;
            }


            double jet_scalefactor =
                reader.eval_auto_bounds("central", BTagEntry::FLAV_B,
                                        fabs(Jet_eta[j]), // absolute value
                                                          // of eta
                                        corrected_jet_pt);
            double jet_scalefactor_up = reader.eval_auto_bounds(
                "up", BTagEntry::FLAV_B, fabs(Jet_eta[j]), corrected_jet_pt);
            double jet_scalefactor_do = reader.eval_auto_bounds(
                "down", BTagEntry::FLAV_B, fabs(Jet_eta[j]), corrected_jet_pt);
            // std::cout<<jet_scalefactor<<"
            // "<<jet_scalefactor_up<<"
            // "<<jet_scalefactor_do<<std::endl;
            t_bJet_SF->push_back(jet_scalefactor);
            t_bJet_SFup->push_back(jet_scalefactor_up);
            t_bJet_SFdown->push_back(jet_scalefactor_do);
        }
        if (veto_event_jvm) {
            if(!ifSync){
                continue;
            }
            else{
                t_pass_jet_veto = false;
            }
        }
        else if(ifSync){
            t_pass_jet_veto = true;
        }      
        h_nValidNotVetoedJets->Fill(0.5);
        t_leadJet_idx = leadJet_idx;
        t_subleadJet_idx = subleadJet_idx;

        //if(t_nbJet_Loose > 1 || t_nbJet > 0){
            ////std::cout << "Too many bJets" << std::endl;
            //continue;
        //}

        //h_nBjetRejection->Fill(0.5);



        // if (t_Jet_pt->size() >= 2) {
        if (t_nJet >= 2 &&
            leadJet_idx != INT_NULL_VALUE &&
            subleadJet_idx != INT_NULL_VALUE) {

            ROOT::Math::PtEtaPhiMVector j1, j2, jj;

            j1.SetCoordinates((*t_Jet_pt)[leadJet_idx],
                              (*t_Jet_eta)[leadJet_idx],
                              (*t_Jet_phi)[leadJet_idx],
                              (*t_Jet_mass)[leadJet_idx]);

            j2.SetCoordinates((*t_Jet_pt)[subleadJet_idx],
                              (*t_Jet_eta)[subleadJet_idx],
                              (*t_Jet_phi)[subleadJet_idx],
                              (*t_Jet_mass)[subleadJet_idx]);

            jj = j1 + j2;

            t_diJet_pt = jj.Pt();
            t_diJet_eta = jj.Eta();
            t_diJet_phi = jj.Phi();
            t_diJet_mass = jj.M();
            t_diJet_mass_mo = jj.M();

            for (int k = 0; k < t_nJet; k++) {
                for (int m = k + 1; m < t_nJet; m++) {
                    j1.SetCoordinates((*t_Jet_pt)[k], (*t_Jet_eta)[k],
                                      (*t_Jet_phi)[k], (*t_Jet_mass)[k]);
                    j2.SetCoordinates((*t_Jet_pt)[m], (*t_Jet_eta)[m],
                                      (*t_Jet_phi)[m], (*t_Jet_mass)[m]);
                    jj = j1 + j2;

                    if (t_diJet_mass_mo < jj.M()) {
                        t_diJet_mass_mo = jj.M();
                    }
                }
            }
        }

        // if (year != "2017") {
        //t_MET_pt = MET_pt
        //t_MET_phi = MET_phi;
        //t_MET_sumEt = MET_sumEt;
        //}
        for (int i = 0; i < nFatJet; i++) {
            t_FatJet_area->push_back(FatJet_area[i]);
            // t_FatJet_btagCMVA->push_back(FatJet_btagCMVA[i]);
            // t_FatJet_btagCSVV2->push_back(FatJet_btagCSVV2[i]);
            //t_FatJet_btagDeepB->push_back(FatJet_btagDeepB[i]);
            t_FatJet_eta->push_back(FatJet_eta[i]);
            t_FatJet_mass->push_back(FatJet_mass[i]);
            t_FatJet_msoftdrop->push_back(FatJet_msoftdrop[i]);
            t_FatJet_n2b1->push_back(FatJet_n2b1[i]);
            t_FatJet_n3b1->push_back(FatJet_n3b1[i]);
            t_FatJet_phi->push_back(FatJet_phi[i]);
            t_FatJet_pt->push_back(FatJet_pt[i]);
            t_FatJet_tau1->push_back(FatJet_tau1[i]);
            t_FatJet_tau2->push_back(FatJet_tau2[i]);
            t_FatJet_tau3->push_back(FatJet_tau3[i]);
            t_FatJet_tau4->push_back(FatJet_tau4[i]);
            //->push_back(FatJet_jetId[i]);
            t_FatJet_subJetIdx1->push_back(FatJet_subJetIdx1[i]);
            t_FatJet_subJetIdx2->push_back(FatJet_subJetIdx2[i]);
        }
        for (int i = 0; i < nSubJet; i++) {
            // t_SubJet_btagCMVA->push_back(SubJet_btagCMVA[i]);
            // t_SubJet_btagCSVV2->push_back(SubJet_btagCSVV2[i]);
            //t_SubJet_btagDeepB->push_back(SubJet_btagDeepB[i]);
            t_SubJet_eta->push_back(SubJet_eta[i]);
            t_SubJet_mass->push_back(SubJet_mass[i]);
            t_SubJet_n2b1->push_back(SubJet_n2b1[i]);
            t_SubJet_n3b1->push_back(SubJet_n3b1[i]);
            t_SubJet_phi->push_back(SubJet_phi[i]);
            t_SubJet_pt->push_back(SubJet_pt[i]);
            t_SubJet_tau1->push_back(SubJet_tau1[i]);
            t_SubJet_tau2->push_back(SubJet_tau2[i]);
            t_SubJet_tau3->push_back(SubJet_tau3[i]);
            t_SubJet_tau4->push_back(SubJet_tau4[i]);
        }
        t_PV_ndof = PV_ndof;
        t_PV_x = PV_x;
        t_PV_y = PV_y;
        t_PV_z = PV_z;
        t_PV_npvs = PV_npvs;
        t_PV_npvsGood = PV_npvsGood;

        t_Rho = Rho_fixedGridRhoFastjetAll;


        if(t_diMuon_bsConstrainedMass > 76 && t_diMuon_bsConstrainedMass < 106){
            h_nInZPeak->Fill(0.5); //in Z +- 15
        }


        if (!is_data) {
            t_genWeight = genWeight;
            t_GenFilter_Efficiency = gen_filter_efficiency;
            // t_puWeight = 1.0;     // puWeight;
            // t_puWeightUp = 1.0;   // puWeightUp;
            // t_puWeightDown = 1.0; // puWeightDown;
            // t_pileup = Pileup_nPU;
            t_pileup = Pileup_nTrueInt;
            t_puWeight = puWeight;
            t_puWeightUp = puWeightUp;
            t_puWeightDown = puWeightDown;
            //  if (year != "2017") {
            t_PrefireWeight = 1.0;
            t_PrefireWeight_Up = 1.0;
            t_PrefireWeight_Down = 1.0;
            //}
            // Keep leptons/neutrinos (11-16), Z/W/H (23-25), and every particle whose *mother* is one of
            {
                auto keepPdg = [](int pdg) {
                    const int a = abs(pdg);
                    return (a >= 11 && a <= 16) || (a >= 23 && a <= 25);
                };
                // pass 1: decide what is kept and its position in the stored subset
                std::vector<int> storedIdx(nGenPart, -1);
                int nStored = 0;
                for (int i = 0; i < nGenPart; i++) {
                    const int mother = GenPart_genPartIdxMother[i];
                    const bool motherKept = mother >= 0 && mother < nGenPart && keepPdg(GenPart_pdgId[mother]);
                    if (keepPdg(GenPart_pdgId[i]) || motherKept)
                        storedIdx[i] = nStored++;
                }
                // pass 2: store, with the mother index remapped into the stored subset
                for (int i = 0; i < nGenPart; i++) {
                    if (storedIdx[i] < 0)
                        continue;
                    const int mother = GenPart_genPartIdxMother[i];
                    t_GenPart_eta->push_back(GenPart_eta[i]);
                    t_GenPart_mass->push_back(GenPart_mass[i]);
                    t_GenPart_phi->push_back(GenPart_phi[i]);
                    t_GenPart_pt->push_back(GenPart_pt[i]);
                    t_GenPart_genPartIdxMother->push_back(
                        (mother >= 0 && mother < nGenPart) ? storedIdx[mother] : -1);
                    t_GenPart_pdgId->push_back(GenPart_pdgId[i]);
                    t_GenPart_status->push_back(GenPart_status[i]);
                    t_GenPart_statusFlags->push_back(GenPart_statusFlags[i]);
                }
            }
            for (int i = 0; i < nGenJet; i++) {
                t_GenJet_eta->push_back(GenJet_eta[i]);
                t_GenJet_mass->push_back(GenJet_mass[i]);
                t_GenJet_phi->push_back(GenJet_phi[i]);
                t_GenJet_pt->push_back(GenJet_pt[i]);
            }
        }
        tree->Fill();
    }
    auto end_time = std::chrono::high_resolution_clock::now();
    auto duration = std::chrono::duration_cast<std::chrono::milliseconds>(end_time - start_time);
    std::cout << "Elapsed time: " << duration.count()/60000 << " minutes" << std::endl;
    if(nentries != 0) {
        std::cout << "Time per event: " << duration.count()/nentries << " milliseconds" << std::endl;
    }
}
