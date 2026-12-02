#!/bin/bash
# First 1M BIGANN base vectors + the 10K public queries (ground truth is computed by prep_policies.py).
set -euxo pipefail
D=${1:-$HOME/data/bigann/1M}; mkdir -p "$D"; cd "$D"
U=https://dl.fbaipublicfiles.com/billion-scale-ann-benchmarks/bigann
N=1000000
[ -f base.1M.u8bin ] || { curl -fL -r 0-$((8 + N*128 - 1)) -o base.1M.u8bin "$U/base.1B.u8bin"
  python3 -c "import struct; f=open('base.1M.u8bin','r+b'); f.write(struct.pack('<II',$N,128)); f.close()"; }
[ -f query.public.10K.u8bin ] || curl -fL -o query.public.10K.u8bin "$U/query.public.10K.u8bin"
ls -la
