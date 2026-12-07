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
System, Advanced, Developer options, Debugging, ADB over Wi-Fi. The Core is an Android 10
engineering build (model `CB01`): **ADB connects as root with no authorisation prompt**, so
while it is on, anyone on the network can take the device over.

Seen over ADB: the app `com.ultrabar.hub` listens on 7431; `com.ultrabar.launch` listens on
UDP 5319 and TCP 8080 (purpose unknown); the module bus is the `can0` interface at
125 kbit/s, and `candump` is installed.

## Module bus (CAN)

Worked out by listening to `can0` and comparing with the Core's own log lines, with two
KnobKeys and a DotKey attached.

Each module has an address. Frames the Core sends it use that address as the CAN id; frames
the module sends use the address plus `0x400`. A message is an 8-byte header frame, followed
by its data in further frames with the same id:

| Byte | Meaning |
| --- | --- |
| 0, 1 | High nibble `F` on a reply; low 12 bits are the sender (`FFF` is the Core) |
| 2 | Sending sub-device (high nibble), receiving sub-device (low nibble) |
| 3 | Command |
| 4 | Sequence number |
| 5 | Data length |
| 6 | CRC-8 of the data (0 when there is none) |
| 7 | CRC-8 of bytes 0 to 6 |

CRC-8 uses polynomial `0x07`, initial value 0, no reflection, no final XOR.

| Command | Seen as |
| --- | --- |
| `0x09` | A module asking to join. The Core replies with an error code and address |
| `0x10` | A module that has just powered up |
| `0x0A` | The Core checking a module is there; the module replies |
| `0x22` | Input from a module, 5 bytes of data |

Input data for a key is `00 00 00 <key> <state>`: key counts from 0; state is 1 pressed,
2 still held (about every 265 ms), 0 released. Input data for a knob turn is
`00 00 <amount> 00`, the amount a signed big-endian 16-bit number (multiples of 10 observed).
The two look alike, so the sub-device decides: on a DotKey sub-device 1 is its keys; on a
KnobKey sub-device 1 is the dial and sub-device 2 the centre key. The dial does not click.
Clockwise turns report positive amounts. A DotKey has two round keys on its left, one above the
other, and an upright pill-shaped key of the same width on its right: index 0 is the pill, 1 the bottom round key and 2
the top round key.

### Announcements

Commands `0x10` (just powered up) and `0x09` (joining) start with the 8-byte serial and a
4-byte product id, big-endian: `0x10000001` is a DotKey, `0x10000002` a KnobKey. A join then
has 4 more bytes ending in the bus address. The Core checks joined modules with `0x0A` about
every 5 seconds.

### Module positions

Nothing seen on the bus, or in the Core's log while modules were reattached, says where a module
sits: it is a shared bus and join messages carry serial, product id and bus address only. Studio
therefore lets the user arrange modules (`domain/layout.py`). The existing Windows companion app
also keeps a user-arranged order rather than reading one from the hardware.

## Open questions

- Message framing, pairing and token flow on 7431.
- How to learn the serial and kind of a module that joined before listening began.
- Why one KnobKey kept asking to join (error code 2) while still sending input.
- Whether the 7431 certificate is the same on every Core. If it is, pinning proves little about
  which device answered, and its private key must be assumed extractable.

`infrastructure/transport/canbus.py` decodes this layer and `adb_bus.py` follows it live. Nothing sends on the bus.

While ADB over Wi-Fi is on, anyone on the network can control the Core, with no prompt.

## Module capabilities

`domain.models.MODULE_CAPABILITIES` records what each module kind offers (buttons, knob, screen, presence sensor). The product-id to kind table (`PRODUCT_IDS`) stays empty until the protocol spike (L01) can read ids from a real Core; unknown ids map to `UNKNOWN`.

## Transport contract tests

Every `DeviceTransport` adapter must pass `tests/contracts/transport.py`: subclass `TransportContract`, provide `transport` and `device` fixtures, and override the `trigger_*` hooks if the adapter can be driven in tests. See `tests/infrastructure/test_mock_contract.py`.
