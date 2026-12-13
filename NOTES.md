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
