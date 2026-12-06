# Device protocols

*Written in our own words from observed behaviour and public interoperability facts; never
copied from proprietary source.* Ticket `L01` fills this page in. Known facts so far:

- The Core is an Android-based device reachable over Wi-Fi ADB on TCP 5555.
- It answers a UDP discovery broadcast on port 5319 with a small JSON announcement.
- An authenticated TLS service listens on TCP 7431 and requires pairing.
- Attached modules appear on a CAN bus and have fixed product ids.

## Module capabilities

`domain.models.MODULE_CAPABILITIES` records what each module kind offers (buttons, knob, screen, presence sensor). The product-id to kind table (`PRODUCT_IDS`) stays empty until the protocol spike (L01) can read ids from a real Core; unknown ids map to `UNKNOWN`.

## Transport contract tests

Every `DeviceTransport` adapter must pass `tests/contracts/transport.py`: subclass `TransportContract`, provide `transport` and `device` fixtures, and override the `trigger_*` hooks if the adapter can be driven in tests. See `tests/infrastructure/test_mock_contract.py`.
