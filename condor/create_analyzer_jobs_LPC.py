#!/usr/bin/python

import os
import sys
import json
sys.path.append('../list')
from listDatasets_Run3 import datasets_info

import utils.version as v

analyzer = "HmmAnalyzer"
analysis = "HiggsMuMu"
outputfile = analysis + "_" + v.ANALYZER_VERSION_NUMBER

EOS_OUTPUT_AREA = "group"
EOS_AREA_BASES = {
    "group": "/store/group/lpchmumu/" + os.getenv("LOGNAME"),
    "user": "/store/user/" + os.getenv("LOGNAME"),
}
if EOS_OUTPUT_AREA not in EOS_AREA_BASES:
    print("EOS_OUTPUT_AREA must be one of: " + ", ".join(EOS_AREA_BASES))
    sys.exit(1)
EOS_BASE = EOS_AREA_BASES[EOS_OUTPUT_AREA]
print("EOS output area: " + EOS_OUTPUT_AREA + " (" + EOS_BASE + ")")

golden_json = {
        '2022':'Cert_Collisions2022_355100_362760_Golden.json',
        '2022EE':'Cert_Collisions2022_355100_362760_Golden.json',
        '2023':'Cert_Collisions2023_366442_370790_Golden.json',
        '2023BPix':'Cert_Collisions2023_366442_370790_Golden.json',
        '2024':'Cert_Collisions2024_378981_386951_Golden.json',
        '2025':'Cert_Collisions2025_391658_398903_Golden.json',
        '2026':'Cert_Collisions2026_401624_403937_golden.json'
        }

# Skip these datasets
skip_dataset = [
    "DoubleMuon_2022A",
    "DoubleMuon_2022B",
    "DoubleMuon_2022C",
    "Muon0_2023B",
    "Muon1_2023B",
]
skip_pattern = [
    # "Summer22",
    # "Summer22EE",
    # "_2022",
    "DYJetstoLL",
    "DYto2L-2Jets_Summer",  # old inclusive FxFx entries (the 0J/1J/2J ones are used)
    "TWminusto4Q",
    "TWminustoLNu2Q",
    "Tbar",
    "TQbar",
    "t-channel",
    "s-channel",
    "ZZto2Nu2Q",
    "WWto4Q",
    "WWtoLNu2Q",
    "WZtoLNu2Q",
    #"DYto2Mu-2Jets",
    "DY50to120",
    "DY120to200",
    "MLL-50",  # inclusive aMC@NLO DY (sync round 2 only): no stitch_frac in the 0J/1J/2J scheme
]

list_datasets = datasets_info.keys()

# Sync round 2 (2024): Data + the MC of the other group's list. Comment out this block to run over everything.
# DY = inclusive + 105to160 + VBFFilter (no 0J/1J/2J): run scripts/compute_DY_stitching.py 2024 --inclusive
# between the analyzer and the tuple stage.
SYNC_ROUND2_DATASETS = [
    # Data 2024
    "Muon0_2024C", "Muon0_2024D", "Muon0_2024E", "Muon0_2024F", "Muon0_2024G", "Muon0_2024H",
    "Muon0_2024I_v1", "Muon0_2024I_v2",
    "Muon1_2024C", "Muon1_2024D", "Muon1_2024E", "Muon1_2024F", "Muon1_2024G", "Muon1_2024H",
    "Muon1_2024I_v1", "Muon1_2024I_v2",
    # Signal: aMC@NLO ggH, powheg VBF
    "GluGluH_amc_Summer24", "GluGluH_amc_Summer24_ext1",
    "VBF_Summer24", "VBF_Summer24_ext1",
    # DY aMC@NLO: inclusive MLL > 50, 105to160, 105to160 VBF-filtered
    "DYto2Mu-2Jets_MLL-50_Summer24",
    "DYto2Mu-2Jets_105to160_Summer24", "DYto2Mu-2Jets_105to160_Summer24_ext1",
    "DYto2Mu-2Jets_105to160_VBFFilter_Summer24",
    # EWK Z: madgraph-pythia8 (M2Mu 105to160, M2J 120)
    "EWK_2Mu2J_pythia_Summer24", "EWK_2Mu2J_pythia_Summer24_ext1",
    # TT
    "TTto2L2Nu_Summer24", "TTtoLNu2Q_Summer24", "TTto4Q_Summer24",
]
#list_datasets = SYNC_ROUND2_DATASETS
# # Use in case you want to run over a specific list of datasets!
'''list_datasets = [
    "DYto2Mu-2Jets_0J_Summer24",
    "DYto2Mu-2Jets_0J_Summer24_ext1",
    "DYto2Mu-2Jets_0J_Summer24_ext2",
    "DYto2Mu-2Jets_1J_Summer24",
    "DYto2Mu-2Jets_1J_Summer24_ext1",
    "DYto2Mu-2Jets_1J_Summer24_ext2",
    "DYto2Mu-2Jets_2J_Summer24",
    "DYto2Mu-2Jets_2J_Summer24_ext1",
    "DYto2Mu-2Jets_2J_Summer24_ext2",
    "DYto2Mu-2Jets_105to160_Summer24",
    "DYto2Mu-2Jets_105to160_Summer24_ext1",
    "DYto2Mu-2Jets_105to160_VBFFilter_Summer24",
    "Muon0_2024C",
    "Muon0_2024D",
    "Muon0_2024E",
    "Muon0_2024F",
    "Muon0_2024G",
    "Muon0_2024H",
    "Muon0_2024I_v1",
    "Muon0_2024I_v2",
    "Muon1_2024C",
    "Muon1_2024D",
    "Muon1_2024E",
    "Muon1_2024F",
    "Muon1_2024G",
    "Muon1_2024H",
    "Muon1_2024I_v1",
    "Muon1_2024I_v2",
]'''


# Test run (python3 create_analyzer_jobs_LPC.py --test_run): only TEST_DATASETS, and only every
# TEST_FILE_STRIDE input file of each list. Files per job still come from listDatasets_Run3.py
TEST_FILE_STRIDE = 20
TEST_DATASETS = [
    "DYto2Mu-2Jets_0J_Summer24",
    #"DYto2Mu-2Jets_0J_Summer24_ext1",
    #"DYto2Mu-2Jets_0J_Summer24_ext2",
    "DYto2Mu-2Jets_1J_Summer24",
    #"DYto2Mu-2Jets_1J_Summer24_ext1",
    #"DYto2Mu-2Jets_1J_Summer24_ext2",
    "DYto2Mu-2Jets_2J_Summer24",
    #"DYto2Mu-2Jets_2J_Summer24_ext1",
    #"DYto2Mu-2Jets_2J_Summer24_ext2",
    "DYto2Mu-2Jets_105to160_Summer24",
    #"DYto2Mu-2Jets_105to160_Summer24_ext1",
    "DYto2Mu-2Jets_105to160_VBFFilter_Summer24",
    "Muon0_2024C",
    "Muon0_2024D",
    "Muon0_2024E",
    "Muon0_2024F",
    "Muon0_2024G",
    "Muon0_2024H",
    "Muon0_2024I_v1",
    "Muon0_2024I_v2",
    "Muon1_2024C",
    "Muon1_2024D",
    "Muon1_2024E",
    "Muon1_2024F",
    "Muon1_2024G",
    "Muon1_2024H",
    "Muon1_2024I_v1",
    "Muon1_2024I_v2",
    "ggH_Summer24",
    "VBF_Summer24",
]

test_run = "--test_run" in sys.argv[1:]
file_stride = 1
if test_run:
    unknown = [name for name in TEST_DATASETS if name not in datasets_info]
    if unknown:
        print("TEST_DATASETS not in listDatasets_Run3.py: " + ", ".join(unknown))
        sys.exit(1)
    list_datasets = TEST_DATASETS
    file_stride = TEST_FILE_STRIDE
    print("TEST RUN: {} datasets, every {}th input file".format(len(list_datasets), file_stride))

include_Z = "F"
include_H = "T"
ifSync = "F"
ifVetoJet = "T"  # jet veto map. T: drop the jets in the veto regions; F: veto the whole event
muon_pt_syst = os.getenv("MUON_PT_SYST", "nominal")
valid_muon_pt_systs = [
    "nominal",
    "scale_up",
    "scale_down",
    "smearing_up",
    "smearing_down",
]
if muon_pt_syst not in valid_muon_pt_systs:
    print("Unsupported MUON_PT_SYST '{}'. Use one of: {}".format(
        muon_pt_syst, ", ".join(valid_muon_pt_systs)))
    sys.exit(1)

# cmsswReleaseVersion = "CMSSW_10_6_5"
CMSSW_BASE_DIR = os.getenv('CMSSW_BASE')
SCRAM_ARCH = os.getenv('SCRAM_ARCH')
# Analyzer_DIR = CMSSW_BASE_DIR + "/src/HmmAna/HmmAna/"
Condor_BASE_DIR = os.getcwd() + "/"
Analyzer_DIR = Condor_BASE_DIR.split("condor/")[0]
# Condor_BASE_DIR = Analyzer_DIR + "condor/"
Inputfiles_DIR = Analyzer_DIR + "list/"

cmsswReleaseVersion = CMSSW_BASE_DIR.split("/")[-1]
print("Using CMSSW version " + cmsswReleaseVersion)
print("Running analysis version " + v.ANALYZER_VERSION_NUMBER)
print("Muon pT systematic " + muon_pt_syst)
print("Jet veto map: " + ("veto jets" if ifVetoJet == "T" else "veto events"))
print("Analyzer: " + "%s/bin/%s"%(Analyzer_DIR, analyzer))

# Create script to send all of the jobs directly
send_all_jobs = open(Condor_BASE_DIR + "/condor_job_sender.sh", "w+")

total_job_number = 0

# Create directory for condor jobs
for dataset_name in list_datasets:
    match_pattern = [True for pattern in skip_pattern if pattern in dataset_name]
    if (dataset_name in skip_dataset) or (True in match_pattern):
        continue

    list_file = dataset_name + ".list"
    print("\n----- %s -----"%(dataset_name))
    if not os.path.exists(Inputfiles_DIR + list_file):
        print("List file does not exist. Skipping!")
        continue

    list_all_runs = open(Inputfiles_DIR + list_file, "r")

    isData, max_runs_per_job, year, type_info, _ = datasets_info[dataset_name]

    if muon_pt_syst == "nominal":
        Output_DIR = "analyzer_%s/"%(outputfile) + "%s/"%(dataset_name)
    else:
        Output_DIR = "analyzer_%s/"%(outputfile) + "%s_"%(dataset_name)+ "%s/"%(muon_pt_syst)

    Job_DIR = Condor_BASE_DIR + Output_DIR
    print("jobdir", Job_DIR)
    if os.path.exists(Job_DIR + "input_list.tgz"):
        print(" (!) Condor directory already exists. Skipping!")
        continue

    # Create condor directories
    os.system("mkdir -p " + Job_DIR)
    os.system("mkdir -p " + Job_DIR + "/log/")
    os.system("mkdir -p " + Job_DIR + "/out/")
    os.system("mkdir -p " + Job_DIR + "/err/")

    #####################################
    # Job splitting
    #####################################
    n_runs_in_job = 0
    n_jobs = 1
    list_runs_in_job = open(Job_DIR + "input_list_%i.txt"%(n_jobs), "w")
    all_runs = [run for run in list_all_runs if run.strip()]
    for run in all_runs[::file_stride]:
        # Close current list of runs and open the next one
        if n_runs_in_job >= max_runs_per_job:
            list_runs_in_job.close()
            n_runs_in_job = 0
            n_jobs += 1
            list_runs_in_job = open(Job_DIR + "input_list_%i.txt"%(n_jobs), "w")

        # Save run path in list
        list_runs_in_job.write(run.rstrip("\n") + "\n")
        n_runs_in_job += 1
    total_job_number += n_jobs
    list_runs_in_job.close()
    # Pack all txt files in a single tar file
    os.system("cd " + Job_DIR + "; tar czf input_list.tgz input_list_*.txt")
    os.system("cd " + Job_DIR + "; rm input_list_*.txt")

    ###################################################
    # Copy run script, executable, and required files
    ###################################################
    os.system("cp " + "%s/condor/template_run_job_LPC.sh"%(Analyzer_DIR) + " " + "%s/run_job_LPC.sh"%(Job_DIR))
    os.system("cp " + "%s/bin/%s"%(Analyzer_DIR, analyzer) + " " + Job_DIR)
    Analyzer_Data_DIR = Analyzer_DIR + "data/"
    Job_Data_DIR = Job_DIR + "/data/"
    os.system("mkdir -p " + Job_Data_DIR)
    os.system("mkdir -p " + Job_Data_DIR + "Rocco/")
    os.system("cp " + "%s/Rocco/RoccoR%s.txt"%(Analyzer_Data_DIR, year) + " " + "%s/Rocco/"%(Job_Data_DIR))
    os.system("mkdir -p " + Job_Data_DIR + "btagSF/")
    os.system("cp " + "%s/btagSF/DeepCSV_94XSF_V3_B_F.csv"%(Analyzer_Data_DIR) + " " + "%s/btagSF/"%(Job_Data_DIR))
    # os.system("mkdir -p " + Job_Data_DIR + "leptonSF/%s"%(year))
    # os.system("cp " + "%s/leptonSF/%s/*.root"%(Analyzer_Data_DIR, year) + " " + "%s/leptonSF/%s/"%(Job_Data_DIR, year))
    os.system("mkdir -p " + Job_Data_DIR + "jetCorrections/%s/"%(year))
    os.system("mkdir -p " + Job_Data_DIR + "jetCorrections/")
    # os.system("cp " + "%s/jetCorrections/%s/jetvetomaps.json.gz"%(Analyzer_Data_DIR, year) + " " + "%s/jetCorrections/%s/"%(Job_Data_DIR, year))

    # os.system("mkdir -p " + Job_Data_DIR + "jetCorrections/%s/"%(year))
    # os.system("cp " + "%s/jetCorrections/%s/jetvetomaps.json.gz"%(Analyzer_Data_DIR, year) + " " + "%s/jetCorrections/%s/"%(Job_Data_DIR, year))
    # os.system("cp " + "%s/jetCorrections/%s/jet_jerc.json.gz"%(Analyzer_Data_DIR, year) + " " + "%s/jetCorrections/%s/"%(Job_Data_DIR, year))
    # os.system("cp " + "%s/jetCorrections/JecConfigAK4.json"%(Analyzer_Data_DIR) + " " + "%s/jetCorrections/%s/"%(Job_Data_DIR, year))
    # os.system("cp " + "%s/jetCorrections/JecConfigAK8.json"%(Analyzer_Data_DIR) + " " + "%s/jetCorrections/%s/"%(Job_Data_DIR, year))
    # os.system("cp " + "%s/jetCorrections/jer_smear.json.gz"%(Analyzer_Data_DIR) + " " + "%s/jetCorrections/%s/"%(Job_Data_DIR, year))
    # os.system("cp " + "%s/jetCorrections/JvmConfig.json"%(Analyzer_Data_DIR) + " " + "%s/jetCorrections/%s/"%(Job_Data_DIR, year))


    os.system("mkdir -p " + Job_Data_DIR + "jetCorrections/%s/"%(year))
    os.system("cp " + "%s/jetCorrections/%s/jetvetomaps.json.gz"%(Analyzer_Data_DIR, year) + " " + "%s/jetCorrections/"%(Job_Data_DIR))
    os.system("cp " + "%s/jetCorrections/%s/jet_jerc.json.gz"%(Analyzer_Data_DIR, year) + " " + "%s/jetCorrections/"%(Job_Data_DIR))
    os.system("cp " + "%s/jetCorrections/JecConfigAK4.json"%(Analyzer_Data_DIR) + " " + "%s/jetCorrections/"%(Job_Data_DIR))
    os.system("cp " + "%s/jetCorrections/JecConfigAK8.json"%(Analyzer_Data_DIR) + " " + "%s/jetCorrections/"%(Job_Data_DIR))
    os.system("cp " + "%s/jetCorrections/jer_smear.json.gz"%(Analyzer_Data_DIR) + " " + "%s/jetCorrections/"%(Job_Data_DIR))
    os.system("cp " + "%s/jetCorrections/JvmConfig.json"%(Analyzer_Data_DIR) + " " + "%s/jetCorrections/"%(Job_Data_DIR))
    #get RazorCommon as well
    if(isData=="T"):
        os.system("mkdir -p " + Job_DIR + "RazorCommon/data/")
        os.system("mkdir -p " + Job_DIR + "RazorCommon/bin/")
        os.system("mkdir -p " + Job_DIR + "RazorCommon/python/")
        os.system("cp -r " + "%s/RazorCommon/data/Run3/"%(Analyzer_DIR) + " " + "%s/RazorCommon/data/"%(Job_DIR))
        os.system("cp " + "%s/bin/%s/FWLiteGoodLumi"%(CMSSW_BASE_DIR,SCRAM_ARCH) + " " "%s/RazorCommon/bin/"%(Job_DIR))
        os.system("cp " + "%s/RazorCommon/python/loadJson.py"%(Analyzer_DIR) + " " "%s/RazorCommon/python/"%(Job_DIR))
    
    os.system("mkdir -p " + Job_Data_DIR + "leptonSF/%s/"%(year))
    os.system("cp " + "%s/leptonSF/%s/muon_scalesmearing.json.gz"%(Analyzer_Data_DIR, year) + " " + "%s/leptonSF/%s/"%(Job_Data_DIR, year))
    os.system("cp " + "%s/leptonSF/%s/muon_Z.json.gz"%(Analyzer_Data_DIR, year) + " " + "%s/leptonSF/%s/"%(Job_Data_DIR, year))
    # DY Z pT reweighting inputs (lib/ZptReweight.h, data/theory/README.md)
    os.system("mkdir -p " + Job_Data_DIR + "theory")
    os.system("cp " + "%s/theory/qt_norm_reweight_ZR.json %s/theory/qt_norm_reweight_SB.json"%(Analyzer_Data_DIR, Analyzer_Data_DIR) + " " + "%s/theory/"%(Job_Data_DIR))
    os.system("mkdir -p " + Job_Data_DIR + "pileup")
    pileup_file = "PileupReweight_Summer%s"%(year[2:])
    if not os.path.exists(Analyzer_Data_DIR + "/pileup/%s.root"%(pileup_file)):
        print(" (!) Pileup file not found for this era. Using 2016 as default.")
        pileup_file = "RunII_2016_data"
    os.system("cp " + Analyzer_Data_DIR + "/pileup/%s.root"%(pileup_file) + " " + "%s/pileup/"%(Job_Data_DIR))

    #####################################
    # Create Condor JDL file
    #####################################
    jobfile_JDL = open(Job_DIR + "/task.jdl", "w+")
    jobfile_JDL.write("Universe  = vanilla" + "\n")
    jobfile_JDL.write("Executable = ./run_job_LPC.sh" + "\n")
    
    if muon_pt_syst == "nominal":
        EOS_OUTPUT_DIR = EOS_BASE + "/analyzer_%s/"%(outputfile) + type_info + "/%s/"%(dataset_name)
    else:
        EOS_OUTPUT_DIR = EOS_BASE + "/analyzer_%s/"%(outputfile) + type_info + "/%s"%(dataset_name) + "_%s/"%(muon_pt_syst)

    # Full /store/... path: template_run_job_LPC.sh writes the output there
    os.system("xrdfs root://cmseos.fnal.gov mkdir -p " + EOS_OUTPUT_DIR)
    args = outputfile + " $(I) " + isData + " " + year + " " + EOS_OUTPUT_DIR + " " + cmsswReleaseVersion + " "  + include_Z + " " + include_H + " " + muon_pt_syst + " " + ifSync + " " + ifVetoJet
    jobfile_JDL.write("Arguments = " + args + "\n")

    jobfile_JDL.write("Log = log/jobR$(I).$(Cluster).$(Process).log" + "\n")
    jobfile_JDL.write("Output = out/jobR$(I).$(Cluster).$(Process).out" + "\n")
    jobfile_JDL.write("Error = err/jobR$(I).$(Cluster).$(Process).err" + "\n")
    jobfile_JDL.write("x509userproxy = $ENV(X509_USER_PROXY)" + "\n")

    transfer_files = Job_DIR + "/run_job_LPC.sh, "
    transfer_files += Job_DIR + "/input_list.tgz, "
    transfer_files += Job_DIR + "/" + analyzer + ", "
    transfer_files += Job_Data_DIR + "/Rocco/RoccoR" + year + ".txt, "
    transfer_files += Job_Data_DIR + "/btagSF/DeepCSV_94XSF_V3_B_F.csv, "
    transfer_files += Job_Data_DIR + "/jetCorrections/jetvetomaps.json.gz, "
    transfer_files += Job_Data_DIR + "/jetCorrections/jet_jerc.json.gz, "
    transfer_files += Job_Data_DIR + "/jetCorrections/JecConfigAK4.json, "
    transfer_files += Job_Data_DIR + "/jetCorrections/JecConfigAK8.json, "
    transfer_files += Job_Data_DIR + "/jetCorrections/jer_smear.json.gz, "
    transfer_files += Job_Data_DIR + "/jetCorrections/JvmConfig.json, "

    transfer_files += Job_Data_DIR + "/leptonSF/" + year + "/muon_scalesmearing.json.gz, "
    transfer_files += Job_Data_DIR + "/leptonSF/" + year + "/muon_Z.json.gz, "
    # DY Z pT reweighting inputs, copied to data/theory/ by the job script (lib/ZptReweight.h)
    transfer_files += Job_Data_DIR + "/theory/qt_norm_reweight_ZR.json, "
    transfer_files += Job_Data_DIR + "/theory/qt_norm_reweight_SB.json, "
    if(isData=="T"):
        transfer_files += Job_DIR + "/RazorCommon/bin/FWLiteGoodLumi, "
        transfer_files += Job_DIR + "/RazorCommon/data/Run3/" + golden_json[year] + ", "
        transfer_files += Job_DIR + "/RazorCommon/python/loadJson.py, "

    transfer_files += Job_Data_DIR + "/pileup/" + pileup_file + ".root"
    jobfile_JDL.write("transfer_input_files = " + transfer_files + "\n")

    jobfile_JDL.write("should_transfer_files = YES" + "\n")
    jobfile_JDL.write("when_to_transfer_output = ON_EXIT" + "\n\n# Resources request\n")
    jobfile_JDL.write("RequestMemory = 1500 \n\n# Jobs selection\n")

    jobfile_JDL.write("Queue I from (")
    for i in range(1, n_jobs+1):
        jobfile_JDL.write(str(i)+"\n")
    jobfile_JDL.write(")\n")
    jobfile_JDL.close()

    print("Send single job with:")
    print(" > cd " + Job_DIR + "; condor_submit task.jdl")
    send_all_jobs.write("cd " + Job_DIR + "\n")
    send_all_jobs.write("condor_submit task.jdl" + "\n")

print("\n----- End -----")
print("Run all generated jobs with:")
print(" > bash condor_job_sender.sh")
print("Expected number of jobs: {}".format(total_job_number))

with open("expected_ana_job_number.json", "w") as f:
    json.dump({"EXPECTED_ANALYZER_JOBS": total_job_number}, f)
    
send_all_jobs.close()
