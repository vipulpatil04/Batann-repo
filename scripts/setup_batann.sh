#!/bin/bash
# Build BatANN (github.com/namanhboi/rdma_anns) on a fresh Ubuntu 22.04/24.04 node.
# Usage:  bash setup_batann.sh 2>&1 | tee ~/setup.log
set -euxo pipefail
export DEBIAN_FRONTEND=noninteractive
J=$(nproc)

sudo DEBIAN_FRONTEND=noninteractive apt-get update -y
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y autoconf automake libtool pkg-config make g++ git wget \
  libaio-dev libgoogle-perftools-dev libboost-all-dev libjemalloc-dev libssl-dev \
  nlohmann-json3-dev libsparsehash-dev python3-pip python3-venv libmkl-full-dev libtbb-dev

# BatANN needs CMake >= 3.29 (apt ships older) -> install via pip
sudo pip3 install --break-system-packages "cmake>=3.29,<4" 2>/dev/null || sudo pip3 install "cmake>=3.29,<4"
hash -r; cmake --version

mkdir -p ~/workspace && cd ~/workspace

# ZeroMQ with draft APIs (BatANN's messaging layer)
[ -d libzmq ] || git clone --depth 1 https://github.com/zeromq/libzmq/
cd libzmq && ./autogen.sh && ./configure --prefix=/usr/local --enable-drafts && make -j$J && sudo make install && sudo ldconfig
cd ~/workspace

# parlaylib
[ -d parlaylib ] || git clone --depth 1 https://github.com/cmuparlay/parlaylib
cd parlaylib && mkdir -p build && cd build && cmake .. && sudo cmake --build . --target install
cd ~/workspace

# Catch2
[ -d Catch2 ] || git clone --depth 1 https://github.com/catchorg/Catch2.git
cd Catch2 && cmake -B build -S . -DBUILD_TESTING=OFF && sudo cmake --build build -j$J --target install
cd ~/workspace

# spdlog
[ -d spdlog ] || git clone --depth 1 https://github.com/gabime/spdlog.git
cd spdlog && mkdir -p build && cd build && cmake .. && sudo cmake --build . -j$J --target install
cd ~/workspace

# BatANN itself
[ -d rdma_anns ] || git clone https://github.com/namanhboi/rdma_anns
cd rdma_anns
git submodule update --init --recursive
(cd extern/liburing && ./configure && make -j$J)

# --- Two small patches (tested): ---
# 1) HEAD commit opens the server's ZeroMQ socket twice -> "Address already in use". Drop the duplicate.
python3 - <<'PY'
p='src/state_send/state_send_server.cpp'; s=open(p).read()
old="""    communicator = std::make_unique<ZMQP2PCommunicator>(
							static_cast<uint64_t>(my_partition_id), address_list);
"""
if old in s: open(p,'w').write(s.replace(old,'')); print("patched duplicate communicator")
PY
# 2) Shrink preallocated buffers (sized for 1 process per 128GB machine) so several servers fit on one node.
sed -i 's/static constexpr uint32_t MAX_L_SEARCH = 2048;/static constexpr uint32_t MAX_L_SEARCH = 512;/; s/^constexpr uint64_t MAX_PRE_ALLOC_ELEMENTS = 100000;/constexpr uint64_t MAX_PRE_ALLOC_ELEMENTS = 10000;/' include/state_send/types.h
sed -i 's/MAX_PRE_ALLOC_ELEMENTS =100000;/MAX_PRE_ALLOC_ELEMENTS =10000;/' include/communicator/region.h

cmake -S. -B build -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DCMAKE_EXPORT_COMPILE_COMMANDS=1 \
  -DTEST_UDL2=OFF -DTEST_UDL1=OFF -DDISK_FS_DISKANN_WRAPPER=OFF -DDISK_FS_DISTRIBUTED=ON \
  -DDISK_KV=OFF -DIN_MEM=OFF -DPQ_KV=OFF -DPQ_FS=ON -DDATA_TYPE=uint8 \
  -DTEST_COMPUTE_PIPELINE=OFF -DBALANCE_ALL=OFF -DCMAKE_BUILD_TYPE=RELEASE -DCMAKE_POLICY_VERSION_MINIMUM=3.5
cmake --build build -j$J

# ParlayANN (builds the Vamana graph)
(cd extern/ParlayANN/algorithms/vamana && make -j$J)

echo "=== BUILD DONE ==="
ls build/src/state_send/ | head -50
ls build/benchmark/state_send/
