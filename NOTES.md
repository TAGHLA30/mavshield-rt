# Notes: choices made when something was not clear

- Commands are accepted only from the main ground station (the first address
  seen on the GCS side). A second real ground station would be read-only.
- Unknown commands that are not in the rule list are allowed from the main GCS.
- Flight modes are ArduCopter mode numbers. PX4 is not supported.
- During takeoff the pilot can still abort with BRAKE, but not with LAND/RTL.
- A GPS jump raises an alert only. Telemetry is never held.
- GPS spoofing happens over the air, so the drone simulator fakes it: the
  attacker sends "gps 500" to a local control port (14570).
- ArduPilot SITL is not used; the two simulators are enough for this demo.
- Replay check: an identical command frame within 30 s.
- Baseline: learns only from GCS-to-drone messages, on five simulated flights
  (logs/normal_flight.csv). It raises an alert and never blocks, because a
  learned model can be wrong.
- A real ground station sends more message types than our simulator. Record new
  training flights with your own ground station before using the baseline.
- Latency = time to parse, check, and send or quarantine one message from the
  GCS side. It does not include waiting time in the network stack.
- Under flood most messages end at the rate guard, so the average gets smaller.
  The normal-flight numbers show the cost of a message that is really forwarded.
- The latency chart is a plain SVG made by sim/plot_latency.py (no matplotlib).
- The QNX timer code (ClockCycles) is written but not compiled or tested yet.
- The main ground station keeps its lock for 30 s of silence. After that the next
  sender takes over. A restarted ground station must wait 30 s or the gateway
  must be restarted. Real protection needs MAVLink 2 signing (not done).
- MAVLink 2 signing check (optional item) was not done.
