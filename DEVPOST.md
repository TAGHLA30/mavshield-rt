# Devpost submission text (draft)

> Before you submit: every line marked **[QNX TODO]** must be done on QNX, or be
> removed. Do not claim a feature that does not run.

**Project name:** MAVShield-RT

**Tagline:** A real-time security guard between the ground station and the drone.

**Category:** Robotics & Medical

## Inspiration

I fly drones with Pixhawk and ArduPilot. MAVLink, the drone's language, does not
check who is talking. One wrong command in flight, for example a forced disarm,
makes the drone fall. Recent research shows that a proxy can stop such commands.
I wanted to build a small one for a real-time operating system.

## What it does

MAVShield-RT sits between the ground station and the drone.

- It drops broken messages.
- It stops floods.
- It knows the flight state, and blocks commands that are dangerous right now.
  Example: disarm in flight. The pilot's LAND and RTL are never blocked.
- It blocks replayed commands and commands from unknown senders.
- It reports GPS jumps and unusual message patterns.
- Blocked commands go to quarantine. They never reach the drone.

## How we built it

- C, with the official MAVLink headers.
- Fake drone, fake ground station and attack scripts in Python with pymavlink.
- A small learned detector: a table of which message usually follows which.
- Latency measured for every message.
- **[QNX TODO]** Built with `qcc` and run on QNX 8.0 in QEMU.
- **[QNX TODO]** `/dev/mavshield` resource manager, message passing, real-time
  priority.

## Challenges

- Stopping attacks without stopping the pilot. The same command can be good on
  the ground and dangerous in the air.
- A flood must not use up the pilot's share of the rate limit.
- A learned detector can give false alarms when its training data is small. So
  we trained it on five different flights, and it only raises alerts.

## Accomplishments

- 70 of 70 scripted attacks detected (14 attack types, 5 flights each).
- 0 false alarms in 5 clean flights (442 ground station messages).
- The drone executed 0 attack commands, and all 5 attacked flights still finished.
- Under a flood of 100,000 messages: 99% handled within 6 microseconds inside the gateway.

These numbers are from Linux, with our own simulators and attack scripts.
**[QNX TODO]** Replace or add the QNX numbers.

## What we learned

- Simple rules that know the flight state are strong and easy to explain.
- Security code must say "no" when it does not know the state.
- **[QNX TODO]** Write one or two things you learned about QNX.

## What's next

- MAVLink 2 signing check.
- Test with ArduPilot SITL, then a real Pixhawk over the radio link.
- PX4 flight modes.

## Built with

C, MAVLink, Python, pymavlink, QNX 8.0 **[QNX TODO]**

## Links

- Code: https://github.com/TAGHLA30/mavshield-rt **[create the repository first]**
- Video: **[add the link]**
