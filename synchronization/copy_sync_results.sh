#!/bin/bash
# Copy the sync round 2 histogram ROOT files (make_sync_histograms.py: histograms/sync_histograms_<era>_<sample>.root)
# to the shared sync area on CERN EOS (reachable from the LPC over xrootd; needs a CMS grid proxy).
#
# Usage: bash copy_sync_results.sh [-f] [-a] [-n] [-e era]
#   -f   overwrite files that already exist at the destination (default: stop if one exists)
#   -a   also copy the JSON / yields files (sync_histograms_<era>.json, sync_weights_<era>.json, sync_yields_<era>.txt)
#   -n   dry run: only print what would be copied
#   -e   era (default 2024)
# Before: voms-proxy-init -voms cms -valid 192:00

host="root://eoscms.cern.ch"
dest="/eos/cms/store/group/phys_higgs/cmshmm/run3_sync/Caltech/round2_sync"
src_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/histograms"

era=2024
overwrite=0
all=0
dry_run=0
while getopts "fane:" opt; do
    case $opt in
        f) overwrite=1 ;;
        a) all=1 ;;
        n) dry_run=1 ;;
        e) era=$OPTARG ;;
        *) sed -n '2,11p' "$0"; exit 1 ;;
    esac
done

files=("$src_dir"/sync_histograms_"${era}"_*.root)
if [[ ! -e "${files[0]}" ]]; then
    echo "No sync_histograms_${era}_*.root in $src_dir (run make_sync_histograms.py first)"
    exit 1
fi
if (( all )); then
    for extra in "sync_histograms_${era}.json" "sync_weights_${era}.json" "sync_yields_${era}.txt"; do
        [[ -e "$src_dir/$extra" ]] && files+=("$src_dir/$extra")
    done
fi

if (( ! dry_run )); then
    if ! voms-proxy-info -exists -valid 0:10 >/dev/null 2>&1; then
        echo "No valid grid proxy: run  voms-proxy-init -voms cms -valid 192:00"
        exit 1
    fi
    xrdfs "$host" mkdir -p "$dest" || { echo "Could not create/access $host/$dest"; exit 1; }
fi

failed=()
for f in "${files[@]}"; do
    name=$(basename "$f")
    target="$host/$dest/$name"
    if (( dry_run )); then
        echo "[dry run] $f -> $target"
        continue
    fi
    if (( ! overwrite )) && xrdfs "$host" stat "$dest/$name" >/dev/null 2>&1; then
        echo "[SKIP] $name already exists at the destination (use -f to overwrite)"
        failed+=("$name (exists)")
        continue
    fi
    echo "Copying $name"
    xrdcp $( (( overwrite )) && echo -f ) --nopbar "$f" "$target" || failed+=("$name")
done

(( dry_run )) && exit 0
echo
xrdfs "$host" ls -l "$dest"
if (( ${#failed[@]} )); then
    echo
    echo "Not copied: ${failed[*]}"
    exit 1
fi
echo "All files copied to $host/$dest"
