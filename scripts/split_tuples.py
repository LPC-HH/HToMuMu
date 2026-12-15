import argparse
import os
from sys import path as sys_path

import uproot

# Read the (tens of GB) BDT_score files in chunks rather than memory-mapping them whole:
# the whole-file map alone exceeds the 16 GiB per-process limit on the LPC login nodes.
UPROOT_OPEN = dict(file_handler=uproot.MultithreadedFileSource)
from pathlib import Path

sys_path.insert(0, str(Path(__file__).resolve().parent.parent / "python"))
from bdt_categories_io import (
    DEFAULT_BDT_VARIANT, get_bdt_cuts, load_bdt_categories, variant_dir_suffix,
)


def get_output_file_name(data_type, path):
    return os.path.join(
        path,
        {
            "data": "allData_combined.root",
            "signal": "output_signal_M125_13TeV_cats_pythia8.root",
            "bkg": "output_bkg.root",
            "DY": "output_DY.root",
            "EWK": "output_EWK.root",
            "TT": "output_TT.root",
            "DiBoson": "output_DiBoson.root",
        }[data_type],
    )


def get_input_file_name(data_type, channel, path):
    return os.path.join(
        path,
        {
            "data": "data_Combined.root",
            "signal": f"{channel}_Combined_BFull_SNottH.root",
            "bkg": "background_Combined.root",
            "DY": "DY_Combined_BFull_SNottH.root",
            "EWK": "EWK_Combined_BFull_SNottH.root",
            "TT": "TT_Combined_BFull_SNottH.root",
            "DiBoson": "DiBoson_Combined_BFull_SNottH.root",
        }[data_type],
    )


def get_tree_name(data_type, channel, category_name):
    if data_type == "data":
        return f"Data_13TeV_{category_name}"

    if data_type == "signal":
        return f"{channel.lower()}_125_13TeV_{category_name}"

    if data_type == "bkg":
        return f"{channel.lower()}_bkg_{category_name}"

    return f"{channel.lower()}_{data_type.lower()}_bkg_{category_name}"


def split_tuples_by_category(
    data_type,
    channel,
    output_file_name,
    branching_ratio,
    bdt_cuts,
    use_bsConstrain,
    file_append,
):
    """channel is the plain channel name (ggH/VBF); file_append ("reCat" and/or the variant's dir
    suffix) picks the BDT_score/<sample>/ input directory and the bdt_cuts key, sample = channel + file_append.
    """

    channels = [channel] if data_type == "data" else ["ggH", "VBF"]
    with uproot.recreate(output_file_name) as file_output:

        for sample_channel in channels:
            sample = sample_channel + file_append

            input_path = f"./root_io/tuples/BDT_score/{sample}/BFull_SNottH/"
            input_file_name = get_input_file_name(data_type, channel, input_path)

            BDT_branch = f"BDT_{sample_channel}"
            CAT_branch = (
                f"is_{sample_channel}_categoryBDT"
                if RECATEGORIZE
                else f"is_{sample_channel}_category"
            )
            selected_branches = [
                "pileup_weight",
                "diMuon_mass",
                "diMuon_bsConstrainedMass",
                BDT_branch,
                CAT_branch,
                "weight_no_lumi",
                "weight",
                "leading_jet_eta",
                "subleading_jet_eta",
            ]
            # Keep all LHE weights for signal samples only
            if data_type == "signal":
                selected_branches += [f"weight_LHEScal_{i}" for i in range(9)]
                selected_branches += [f"weight_LHEPd_{i}" for i in range(103)]

            # print(f"[Info] Processing sample: {channel}")
            print(f"[Info] Opening input file: {input_file_name}")
            print(f"[Info] Using BDT branch: {BDT_branch}")
            print(f"[Info] Using CAT branch: {CAT_branch}")
            mass_branch = "diMuon_bsConstrainedMass" if use_bsConstrain else "diMuon_mass"
            edges = bdt_cuts[sample]

            with uproot.open(input_file_name, **UPROOT_OPEN) as input_file:
                input_tree = input_file["tree_output"]
                print(f"[Info] Initial events: {input_tree.num_entries}")
                empty = input_tree.arrays(selected_branches, entry_stop=0, library="np")
                if data_type == "signal":
                    empty["weight"] = empty["weight"] / branching_ratio
                empty["CMS_hgg_mass"] = empty[mass_branch]
                branch_types = {name: array.dtype for name, array in empty.items()}

                categories = []
                for index, (low, high) in enumerate(zip(edges[:-1], edges[1:])):
                    name = f"{sample_channel}cat{len(edges) - index - 1}"
                    tree = file_output.mktree(get_tree_name(data_type, channel, name), branch_types)
                    categories.append((name, low, high, tree))

                for branches in input_tree.iterate(
                    selected_branches, step_size=250_000, library="np"
                ):
                    if data_type == "signal":
                        branches["weight"] = branches["weight"] / branching_ratio
                    mass = branches[mass_branch]
                    branches["CMS_hgg_mass"] = mass
                    score = branches[BDT_branch]
                    baseline = (branches[CAT_branch] == 1) & (mass >= 110) & (mass <= 150)

                    for _, low, high, tree in categories:
                        cuts = baseline & (score > low) & (score < high)
                        if cuts.any():
                            tree.extend({name: array[cuts] for name, array in branches.items()})

                for name, low, high, tree in categories:
                    print(f"[Info] {name} ({low}, {high}): {tree.num_entries} selected events")

    print(f"[Done] Created: {output_file_name}")


RECATEGORIZE = False

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Split BDT-scored tuples into per-category trees."
    )
    parser.add_argument(
        "data_type", choices=["data", "signal", "bkg", "DY", "EWK", "TT", "DiBoson"],
    )
    parser.add_argument(
        "channel", choices=["ggH", "VBF"],
    )
    parser.add_argument(
        "-r",
        "--recategorize",
        action="store_true",
        help="use the re-categorization BDT branches/cuts",
    )
    parser.add_argument(
        "-v",
        "--variant",
        help=f"train.py variant label of the BDT scores (default: {DEFAULT_BDT_VARIANT}). "
        "Reads BDT_score/<channel><dir suffix>/ (dir suffix = label without '_', e.g. "
        "asimovFitflatMassRes), uses the cuts saved by plot_BDT_Categories.py --variant <label>, "
        "and adds the variant suffix to the output directory when selected explicitly.",
    )
    args = parser.parse_args()

    RECATEGORIZE = args.recategorize
    data_type = args.data_type
    channel = args.channel
    branching_ratio = 2.16e-4  # lib/Run3Constants.h H_TO_MUMU_BRANCHING_RATIO
    use_bsConstrain = True

    # same order as the BDT_score directories (xgb_utils.scoring_paths): reCat, then the variant
    variant = DEFAULT_BDT_VARIANT if args.variant is None else args.variant
    recat_suffix = "reCat" if RECATEGORIZE else ""
    file_append = recat_suffix + variant_dir_suffix(variant)
    output_suffix = recat_suffix
    if args.variant is not None:
        output_suffix += args.variant.replace("_", "")
    out_path = f"./root_io/tuples/split_tuples/{channel}{output_suffix}"
    output_file_name = get_output_file_name(data_type, out_path)

    print(f"[Config] Using data_type = {data_type}")
    print(f"[Config] Using channel   = {channel}")
    print(
        f"[Config] BDT variant     = {variant} (BDT_score/<channel>{file_append}/, cuts key <channel>{file_append})"
    )
    print(f"[Config] Output file= {output_file_name}")
    print(f"[Config] Branching Ratio = {branching_ratio}")
    print(f"[Config] Use bsConstrain = {use_bsConstrain}")
    print(f"[Config] Using BDT reCat = {RECATEGORIZE}")

    os.makedirs(out_path, exist_ok=True)

    mass_variable = "diMuon_bsConstrainedMass" if use_bsConstrain else "diMuon_mass"
    bdt_categories_info = load_bdt_categories()
    ch_list = [ch + file_append for ch in ("ggH", "VBF")]
    bdt_cuts = {
        ch: get_bdt_cuts(
            bdt_categories_info, ch, "Combined", "BFull_SNottH", mass_variable
        )
        for ch in ch_list
    }

    split_tuples_by_category(
        data_type,
        channel,
        output_file_name,
        branching_ratio,
        bdt_cuts,
        use_bsConstrain,
        file_append,
    )
