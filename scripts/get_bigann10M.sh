#!/bin/bash
# Download real BIGANN data (the dataset BatANN used): first 10M base vectors, 10K queries, official 10M ground truth.
set -euxo pipefail
D=${1:-$HOME/data/bigann/10M}; mkdir -p "$D"; cd "$D"
U=https://dl.fbaipublicfiles.com/billion-scale-ann-benchmarks
N=10000000
# first 10M vectors of the 1B file (8-byte header + 10M*128 bytes), then fix the header to say 10M
curl -fL -r 0-$((8 + N*128 - 1)) -o base.10M.u8bin "$U/bigann/base.1B.u8bin"
python3 -c "
import struct; f=open('base.10M.u8bin','r+b'); f.write(struct.pack('<II',$N,128)); f.close()"
curl -fL -o query.public.10K.u8bin "$U/bigann/query.public.10K.u8bin"
curl -fL -o bigann-10M "$U/GT_10M/bigann-10M"
ls -la
