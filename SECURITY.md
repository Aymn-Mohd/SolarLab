# Security Policy

## Supported Versions

Security fixes are applied to the latest stable release on `main`:

| Version | Supported |
| --- | --- |
| `v1.0.x` (`main`) | Yes |
| `< 1.0.0` | No |

## Scope

This policy covers code tracked in this repository, including:

- The Python CPU simulator and evaluation scripts (`sim.py`, `evaluate.py`, `solar/`, `v8/`)
- The WebGL 2 SolarLab Studio source and CLI verifier (`studio/`, `maps/studio.*`)
- ROS 2 Humble bridge, bag replay, and Isaac Sim launcher scripts (`maps/`, `twin/`, `studio/isaac-*.sh`)

External runtimes (NVIDIA Isaac Sim, ROS 2 Humble, FAST-LIO2, ORB-SLAM3, KISS-ICP) and third-party weather APIs (Open-Meteo / CAMS) are maintained upstream and should be reported to their respective maintainers.

## Operational Safety Notes

- All ROS 2 launchers default to `ROS_LOCALHOST_ONLY=1` (`ROS_DOMAIN_ID=105`) and loopback-only dashboard bindings. Do not expose simulation dashboards or unauthenticated ROS 2 DDS domains onto untrusted networks.
- SolarLab is a synthetic research simulator and is **not** safety-certified for controlling physical robots or live photovoltaic equipment without independent hardware validation and safety interlocks.

## Reporting a Vulnerability

**Please do not report security vulnerabilities through public GitHub issues.**

Instead, please report them privately using GitHub's built-in private vulnerability reporting:

- Open a draft advisory at: **https://github.com/Aymn-Mohd/SolarLab/security/advisories/new**

Please include:

- A description of the vulnerability and affected files or commands
- Steps to reproduce or a minimal proof of concept
- Potential impact and any suggested mitigation

You can expect an initial acknowledgement within **5 business days**. Once confirmed, we will coordinate a fix and credit you in the release notes unless you prefer to remain anonymous.
