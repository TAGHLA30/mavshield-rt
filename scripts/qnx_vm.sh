#!/bin/sh
# QNX virtual machine for MAVShield. NOT TESTED YET: written before the SDP was
# installed. Everything it creates is in qnxvm/ (ignored by git). No sudo here;
# if mkqnximage itself asks for a password, type it in your own terminal.
#
#   scripts/qnx_vm.sh start    build the image (first time) and boot it
#   scripts/qnx_vm.sh ip       print the VM address
#   scripts/qnx_vm.sh deploy   copy the gateway and the training log to the VM
#   scripts/qnx_vm.sh ssh      open a shell on the VM
#   scripts/qnx_vm.sh bench    run the 4 latency tests against the VM
#   scripts/qnx_vm.sh stop     shut the VM down
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
VM=$ROOT/qnxvm
DIR=/tmp/mavshield   # on the VM; /tmp is empty after a reboot: deploy again
KEY=$VM/id_ed25519

command -v mkqnximage >/dev/null || { echo "first: . ~/qnx800/qnxsdp-env.sh"; exit 1; }
mkdir -p "$VM"
cd "$VM"
OPTS="-i $KEY -o IdentitiesOnly=yes -o UserKnownHostsFile=$VM/known_hosts -o StrictHostKeyChecking=accept-new"
ip() { mkqnximage --getip; }

case "${1:-}" in
start)
    # a key only for this VM, so that no password is needed
    [ -f "$KEY" ] || ssh-keygen -q -t ed25519 -N "" -f "$KEY"
    mkqnximage --type=qemu --arch=x86_64 --ssh-ident="$KEY.pub" --run=-h
    ;;
ip)     ip ;;
deploy)
    make -C "$ROOT" qnx
    addr=$(ip)
    ssh $OPTS root@"$addr" "mkdir -p $DIR"
    scp $OPTS "$ROOT/build/qnx-x86_64/mavshield" "$ROOT/logs/normal_flight.csv" root@"$addr":$DIR/
    echo "deployed to root@$addr:$DIR"
    ;;
ssh)    exec ssh $OPTS root@"$(ip)" ;;
bench)
    addr=$(ip)
    cd "$ROOT"
    .venv/bin/python sim/benchmark.py --host "$addr" --remote "ssh $OPTS root@$addr" \
        --remote-dir "$DIR" --label "QNX 8.0 in QEMU (not real hardware)" --out results/qnx
    ;;
stop)   mkqnximage --stop ;;
*)      sed -n '2,13p' "$ROOT/scripts/qnx_vm.sh"; exit 2 ;;
esac
