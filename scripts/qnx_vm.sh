#!/bin/sh
# QNX 8.0 virtual machine for MAVShield, without root.
#
# mkqnximage builds the image. We start QEMU ourselves with user networking,
# because "mkqnximage --run" needs a network bridge, which needs root.
# Ports are opened on 127.0.0.1 only. Everything is in qnxvm/ (ignored by git).
# First: . ~/qnx800/qnxsdp-env.sh
#
#   scripts/qnx_vm.sh start    build the image (first time) and boot it
#   scripts/qnx_vm.sh deploy   build the gateway and copy it to the VM
#   scripts/qnx_vm.sh ssh      open a shell on the VM (or run a command)
#   scripts/qnx_vm.sh bench    run the 4 latency tests against the VM
#   scripts/qnx_vm.sh eval     latency and attack evaluation against the VM
#   scripts/qnx_vm.sh stop     shut the VM down
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
VM=$ROOT/qnxvm
DIR=/data/home/root/mavshield
KEY=$VM/id_ed25519
SSH_PORT=2222
GCS_PORT=14550
DRONE_PORT=14560

command -v mkqnximage >/dev/null || { echo "first: . ~/qnx800/qnxsdp-env.sh"; exit 1; }
mkdir -p "$VM"
cd "$VM"
OPTS="-i $KEY -o IdentitiesOnly=yes -o UserKnownHostsFile=$VM/known_hosts -o StrictHostKeyChecking=accept-new -o ConnectTimeout=5 -o LogLevel=ERROR"
target() { ssh $OPTS -p $SSH_PORT root@127.0.0.1 "$@"; }
running() { [ -f output/qemu.pid ] && kill -0 "$(cat output/qemu.pid)" 2>/dev/null; }

case "${1:-}" in
start)
    # a key only for this VM, so that no password is needed
    [ -f "$KEY" ] || ssh-keygen -q -t ed25519 -N "" -f "$KEY"
    if [ ! -f output/disk-qemu.vmdk ]; then
        MKQNXIMAGE_NOPROMPT=1 mkqnximage --type=qemu --arch=x86_64 \
            --ssh-ident="$KEY.pub" --force --build </dev/null
    fi
    if running; then echo "VM is already running"; exit 0; fi
    rm -f known_hosts
    fwd="hostfwd=tcp:127.0.0.1:$SSH_PORT-:22"
    fwd="$fwd,hostfwd=udp:127.0.0.1:$GCS_PORT-:$GCS_PORT"
    fwd="$fwd,hostfwd=udp:127.0.0.1:$DRONE_PORT-:$DRONE_PORT"
    qemu-system-x86_64 --enable-kvm -cpu host -smp 2 -m 1G \
        -drive file=output/disk-qemu.vmdk,if=ide,id=drv0 \
        -kernel output/ifs.bin \
        -netdev user,id=net0,$fwd \
        -device virtio-net-pci,netdev=net0,mac=52:54:00:4d:41:56 \
        -object rng-random,filename=/dev/urandom,id=rng0 \
        -device virtio-rng-pci,rng=rng0 \
        -display none -serial file:output/qemu.out \
        -pidfile output/qemu.pid -daemonize
    echo "booting, waiting for ssh..."
    tries=0
    until target true 2>/dev/null; do
        tries=$((tries + 1))
        [ $tries -lt 60 ] || { echo "no ssh, see qnxvm/output/qemu.out"; exit 1; }
        sleep 2
    done
    target uname -a
    ;;
deploy)
    make -C "$ROOT" qnx
    target "mkdir -p $DIR"
    scp $OPTS -P $SSH_PORT "$ROOT/build/qnx-x86_64/mavshield" \
        "$ROOT/logs/normal_flight.csv" root@127.0.0.1:$DIR/
    echo "deployed to the VM: $DIR"
    ;;
ssh)    shift; target "$@" ;;
bench)
    shift
    cd "$ROOT"
    .venv/bin/python sim/benchmark.py --host 127.0.0.1 \
        --remote "ssh $OPTS -p $SSH_PORT root@127.0.0.1" --remote-dir "$DIR" \
        --label "QNX 8.0 in QEMU/KVM, user networking (not real hardware)" \
        --out results/qnx "$@"
    ;;
eval)
    cd "$ROOT"
    export MAVSHIELD_SSH="ssh $OPTS -p $SSH_PORT root@127.0.0.1" MAVSHIELD_DIR="$DIR"
    .venv/bin/python -u sim/latency_test.py
    .venv/bin/python sim/plot_latency.py
    .venv/bin/python -u sim/evaluate.py --flights 5
    ;;
stop)
    if running; then kill "$(cat output/qemu.pid)"; echo "VM stopped"
    else echo "VM is not running"; fi
    ;;
*)      sed -n '2,16p' "$ROOT/scripts/qnx_vm.sh"; exit 2 ;;
esac
