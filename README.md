# MAVShield-RT

A real-time MAVLink security gateway for QNX 8.0. **Work in progress.**

## Quick start (Linux)

    git clone --recurse-submodules <repo-url>
    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
    make test

Run it in three terminals:

    ./build/linux/mavshield -v
    .venv/bin/python sim/drone_sim.py
    .venv/bin/python sim/gcs_sim.py
