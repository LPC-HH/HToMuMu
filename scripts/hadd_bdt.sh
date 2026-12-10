#!/bin/bash

channel_US=$1
append=${2-asimovFitflatMassRes}   # pass "" for the base BDT_score/<channel>/ directory

path=./root_io/tuples/BDT_score/${channel_US}${append}/BFull_SNottH
echo "$path"

mkdir -p "$path"
cp ./scripts/hadd_template.sh "$path/hadd.sh"
cd "$path" || exit 1

bash hadd.sh "$channel_US" "$append"
