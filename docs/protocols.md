# Device protocols

*Written in our own words from observed behaviour and public interoperability facts; never
copied from proprietary source.* Ticket `L01` fills this page in. Known facts so far:

Observed against a real Core (firmware `1.0.9(9)`) unless marked *unverified*. The
discovery request text and reply field names were first read from the documentation and
discovery module of a third-party app, then confirmed on the device.

## Discovery (UDP 5319)

Send the ASCII text `discovery.ultrabar` to port 5319, by broadcast (subnet or
`255.255.255.255`) or directly to an address. The Core answers from port 5319 to the sender's
port with one JSON object:

| Field | Example | Meaning |
| --- | --- | --- |
| `name` | `ultrabar` | Fixed |
| `tcpPort` | `7431` | The encrypted service, not ADB |
| `serialNo` | 16 letters and digits | Device serial |
| `ver` | `1.0.9(9)` | Firmware version |
| `ip` | the Core's address | Studio uses the packet's source instead |

The Core was not heard announcing itself unprompted. Replies are not authenticated: treat them
as a hint.

## Encrypted service (TCP 7431)

TLS 1.3 with a self-signed RSA 4096 certificate (subject `CN=ultrabar.local`, no subject
alternative names), so normal certificate checking cannot apply and a client has to pin it.
No client certificate is requested. *Unverified:* the service needs approval on the Core's
screen before it accepts requests, and it reports the module inventory.

## Android debugging (TCP 5555)

Closed unless the owner turns it on, on the Core: swipe down, press and hold the gear, then
System, Advanced, Developer options, Debugging, ADB over Wi-Fi (*menu path unverified here*).

## Open questions

- Message framing, pairing and token flow on 7431.
- How module inventory and key or knob events are read, and the module product ids.
- Whether the certificate is the same on every Core. If it is, pinning proves little about
  which device answered, and its private key must be assumed extractable.

## Module capabilities

`domain.models.MODULE_CAPABILITIES` records what each module kind offers (buttons, knob, screen, presence sensor). The product-id to kind table (`PRODUCT_IDS`) stays empty until the protocol spike (L01) can read ids from a real Core; unknown ids map to `UNKNOWN`.

## Transport contract tests

Every `DeviceTransport` adapter must pass `tests/contracts/transport.py`: subclass `TransportContract`, provide `transport` and `device` fixtures, and override the `trigger_*` hooks if the adapter can be driven in tests. See `tests/infrastructure/test_mock_contract.py`.
