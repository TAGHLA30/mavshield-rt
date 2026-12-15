#!/bin/bash
# Stops every demo program on the PC and the gateway in the VM (the VM keeps running).
source "$(dirname "$0")/common.sh"
kill_pgid
pkill -f "sim/drone_sim.py" 2>/dev/null
pkill -f "sim/gcs_sim.py" 2>/dev/null
pkill -f "scripts/demo/relay.py" 2>/dev/null
if [ -f "$ROOT/qnxvm/output/qemu.pid" ] && kill -0 "$(cat "$ROOT/qnxvm/output/qemu.pid")" 2>/dev/null; then
    stop_gateway_vm
fi
echo "demo programs stopped (VM left running)"
