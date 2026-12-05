# Candidate binding checks executed by TJS-224 (adversarial assurance), 2026-09-20 ~22:30 UTC

## sha256 of quoted inputs
06fa80c64fe1a4d4eca78715aecfe6c332a6bb7204f03b199aef68c96b7eb6b4  research/f4-port-tjs187-2026-09-20.md
14e5ae4fc58ea208ec2f120f8881bd9076154d15be30de5fbe6fa3d8653e51f5  research/f4-port-tjs187-2026-09-20.zip
a538ca6f56e176c80e8fe12a40a3e419e10a9985c3de12e84cf6b9bd30a655bd  research/evidence/f4-port-tjs187-2026-09-20/MANIFEST.sha256
0b28c5d96d33de90436ec7cdce2d58bf5af8c29d2a3f0c98202d57bde89dede6  spikes/p2pool/meownero-local.patch
bbc3240607bf40bd3db7e13f011ccf9eda431dddd751918a3ebf4e3aaf129fad  build/tjs187-port-20260920/source/build-local/p2pool
fcfc40a1f511674b268ccc1ec4d044549bab7bfecd36e8fd37fbe9f54811033f  build/tjs187-port-20260920/source/build-local/librandomx.so
b79cb49dbea95c0eeff7dca8c945d65f4fab3d49fb626fcbe7a9343569d4a2c1  build/repro-selected-20260918/selected-9-90/first/source/build/release/bin/monerod
5782abee489e8b245b42fd237ece34d6df1c67929c552960755fab41de3a921a  build/repro-selected-20260918/selected-9-90/first/source/build/release/bin/monero-wallet-rpc

## manifest entries
527

## sha256sum -c MANIFEST.sha256 (summary)
OK 527

## repo HEAD
9736fa587c0ed9de588153f359d965f6b8c319d9

## candidate source tree
9bac5bdd6c5a729a2c3824430c2aeb6049faa8e4
0b28c5d96d33de90436ec7cdce2d58bf5af8c29d2a3f0c98202d57bde89dede6  -
 12bd428622c103787449f607b19d459a78aabea8 external/src/RandomX (12bd428)
 88c28b1f91a02a041040595c25e20d0f322e609c external/src/cppzmq (heads/master)
 ccc8ce72be964be3740896206e930538c257583f external/src/curl (ccc8ce7)
 593eea155433f694c4291fea84de5d4a5388f651 external/src/libuv (593eea1)
 43a1db7dbab5680b351f723ba3baeb86f7bb0b38 external/src/rapidjson (heads/master)
 cd9ea864b86fcb742e3a0d1c2eebbdf7b0b6af31 external/src/robin-hood-hashing (heads/master)

## zip content vs report + evidence dir
IDENTICAL (529 files)

## builder image
sha256:10a15debf7142412a29cb4cd77fd1bdfa6081b24b94a867b3c19e62ec7061c3e [meownero-chain-builder:latest meownero-monero-builder:latest]
