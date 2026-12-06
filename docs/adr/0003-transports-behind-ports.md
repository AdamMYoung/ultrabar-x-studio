# Device transports behind ports, clean-room

**Status:** accepted

## Decision

ADB, CoreBridge and discovery sit behind `DeviceTransport`/`DeviceDiscovery` with a mock and shared contract tests, so the app is developed and tested without hardware and protocols are documented in our own words.
