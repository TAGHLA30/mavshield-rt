# Devpost submission text (draft)

> Before you submit: fill or remove every line in **[brackets]**. Do not claim a
> feature that does not run. A QNX hackathon entry needs the QNX port first.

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
- **[Add only after it is built and tested on QNX.]**

## Challenges

- Stopping attacks without stopping the pilot. The same command can be good on
  the ground and dangerous in the air.
- A flood must not use up the pilot's share of the rate limit.
- A learned detector can give false alarms when its training data is small. So
  we trained it on five different flights, and it only raises alerts.

## Accomplishments

- 75 of 75 scripted attacks detected (15 attack types, 5 flights each).
- 0 false alarms in 5 clean flights (444 ground station messages).
- The drone executed 0 attack commands, and all 5 attacked flights still finished.
- Flood of 10,000 messages/s: 0 of 1400 real HEARTBEAT and position messages lost;
  end-to-end p99 260 µs, worst 1.2 ms.
- Inside the gateway, under a flood of 100,000 messages: 99% within 5.2 µs.

These numbers are from Linux, with our own simulators and attack scripts. We do
not claim constant processing time, and we have not measured on QNX yet.

## What we learned

- Simple rules that know the flight state are strong and easy to explain.
- Security code must say "no" when it does not know the state.
- **[Write one or two things you learned about QNX, after the port.]**

## What's next

- The QNX 8.0 port, and timing measurements there.
- Test with ArduPilot SITL, then a real Pixhawk over the radio link.
- PX4 flight modes.

## Built with

C, MAVLink, Python, pymavlink. **[Add QNX 8.0 only after the port works.]**

## Links

- Code: https://github.com/TAGHLA30/mavshield-rt **[create the repository first]**
- Video: **[add the link]**
