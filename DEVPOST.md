# Devpost submission text (draft)

> Before you submit: fill or remove every line in **[brackets]**. Do not claim a
> feature that does not run.

**Project name:** MAVShield-RT

**Tagline:** A security guard between the ground station and the drone.

**Category:** Robotics & Medical

## Inspiration

I fly drones with Pixhawk and ArduPilot. MAVLink, the drone's language, does not
check who is talking. One wrong command in flight, for example a forced disarm,
makes the drone fall. Recent research shows that a proxy can stop such commands.
I wanted to build a small one for QNX, a real-time operating system.

## What it does

MAVShield-RT sits between the ground station and the drone.

- It drops broken messages.
- It stops floods.
- It knows the flight state, and blocks commands that are dangerous right now.
  Example: disarm in flight. The pilot's LAND and RTL are never blocked.
- It blocks replayed commands and commands from unknown senders.
- It reports GPS integrity anomalies (sudden jumps) and unusual message patterns.
- MAVLink 2 signing exists but must be enabled; MAVShield can enforce it.
- Blocked commands go to quarantine. They never reach the drone.

## How we built it

- C, with the official MAVLink headers.
- Fake drone, fake ground station and attack scripts in Python with pymavlink.
- A small learned detector: a table of which message usually follows which.
- Latency measured for every message, and a benchmark with 4 load tests.
- Built with `qcc` and run on QNX 8.0 in QEMU, without root (user networking).
- A QNX resource manager: `cat /dev/mavshield` shows counters, alerts and flight
  state.
- The detectors can run in their own process (QNX message passing). A supervisor
  restarts it if it crashes or freezes; meanwhile commands are blocked, but the
  pilot's LAND and RTL still pass.
- Real-time thread priorities, the slog2 system logger and `ClockCycles()`.

## Challenges

- Stopping attacks without stopping the pilot. The same command can be good on
  the ground and dangerous in the air.
- A flood must not use up the pilot's share of the rate limit.
- A learned detector can give false alarms when its training data is small. So
  we trained it on five different flights, and it only raises alerts.

## Accomplishments

On QNX 8.0 in a QEMU virtual machine:

- 75 of 75 scripted attacks detected, 0 false alarms in 5 clean flights.
- The drone executed 0 attack commands, and all attacked flights still finished.
- Flood of 10,000 messages/s: no real HEARTBEAT or position message lost,
  end-to-end p99 0.74 ms.
- Under attack, with the CPU also kept busy by four other programs: p99 0.26 ms
  with QNX priorities, about 9 seconds and lost messages without them (a
  synthetic test).
- A crashed or frozen detector process is restarted during flight.

These use our own simulators and attack scripts. They are virtual machine
numbers, not a timing guarantee, and not real hardware.

## What we learned

- Simple rules that know the flight state are strong and easy to explain.
- Security code must say "no" when it does not know the state.
- The same POSIX C code built on QNX with very small changes. The logger needs
  `-lslog2`.
- A thread with a low priority can be starved completely. Our logger never ran
  when the CPU was busy, so security events were not written.
- A frozen server keeps its client waiting even with `TimerTimeout()`, so we
  added a watchdog.
- **[Add something you learned yourself.]**

## What's next

- Measurements on real hardware, a security policy (secpol), and
  SCHED_SPORADIC.
- Test with ArduPilot SITL, then a real Pixhawk over the radio link.
- PX4 flight modes.

## Built with

QNX 8.0, C, MAVLink, QEMU, Python, pymavlink

## Links

- Code: https://github.com/TAGHLA30/mavshield-rt **[create the repository first]**
- Video: **[add the link]**
