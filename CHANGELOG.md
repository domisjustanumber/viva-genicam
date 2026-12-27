# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Changes that are merged but not yet released are listed under **Unreleased**
below. Each release series has its own file in [`changelog/`](changelog/); a
release opens with what to read before upgrading.

## [Unreleased]

### Added

- **JPEG streams.** GVSP payload types `0x0006` and `0x4006` (JPEG, and JPEG
  with chunks) are received: a frame's `is_jpeg()` says so, its payload is the
  JPEG and `data_format` is the format it decodes to. Resend, extended IDs and
  chunks work as for an image ([ADR-0037](docs/adrs/adr0037-jpeg-payload-and-stream-channels.md)).
- **H.264 streams.** GVSP payload types `0x0008` and `0x4008` (H.264, and H.264
  with chunks) are received: a frame's `is_h264()` says so, and its payload is
  the H.264 data as the camera sent it. The leader has no timestamp, so `ts_dev`
  is `None` ([ADR-0037](docs/adrs/adr0037-jpeg-payload-and-stream-channels.md)).
- **Stream channel choice.** `StreamOptions::channel` and Python
  `Camera.stream(channel=...)` open a stream channel other than 0.
- **A stream on a socket this process binds.** Python `listen_stream()`
  receives one stream channel with no camera connection, for a receiver that
  holds the control channel in another process. `FrameStream.local_port`
  gives the port. Rust adds `FrameStream::from_socket_with_rcvbuf`.
- **A device on another control port.** `discover_ip_at` (Python
  `discover_ip(port=...)`) finds a device that answers on a port other than
  3956, and `DeviceInfo::control_port` keeps that port for the connection.
  `listen_stream(camera_port=...)` asks that port for lost packets. The
  Python `FakeGigeCamera(port=0)` now works end to end.
- **No inbound firewall rule.** Before the packet-size test, a unicast stream
  sends one packet from its socket to the port the camera streams from
  (`GevSCSP`), so a stateful firewall such as Windows Firewall lets the stream
  in. The packet goes out again every 20 s, so the stream also comes in after a
  pause. `listen_stream(camera_stream_port=...)` does the same with no camera
  connection. Rust adds `GigeDevice::stream_source_port` and
  `FrameStream::keep_firewall_open`.
- **Serial number from discovery.** Python `GigeDeviceInfo` gains `serial`,
  `version` and `user_name` from the Discovery ACK, as the Rust `DeviceInfo`
  has them, so two cameras of one model can be told apart before a connection.
- **More wheels.** Python wheels for Intel Macs and for Linux on ARM. A
  `wheels-v*` tag attaches the wheels to a GitHub release with their SHA-256.

## Releases

| Series | Releases | File |
|--------|----------|------|
| 0.13 | 0.13.1 (2026-12-07), 0.13.0 (2026-12-04) | [changelog/0.13.md](changelog/0.13.md) |
| 0.12 | 0.12.0 (2026-11-14) | [changelog/0.12.md](changelog/0.12.md) |
| 0.11 | 0.11.0 (2026-10-30) | [changelog/0.11.md](changelog/0.11.md) |
| 0.10 | 0.10.0 (2026-10-17) | [changelog/0.10.md](changelog/0.10.md) |
| 0.9 | 0.9.0 (2026-10-13) | [changelog/0.9.md](changelog/0.9.md) |
| 0.8 | 0.8.0 (2026-10-10) | [changelog/0.8.md](changelog/0.8.md) |
| 0.7 | 0.7.0 (2026-09-30) | [changelog/0.7.md](changelog/0.7.md) |
| 0.6 | 0.6.0 (2026-09-24) | [changelog/0.6.md](changelog/0.6.md) |
| 0.5 | 0.5.0 (2026-08-26) | [changelog/0.5.md](changelog/0.5.md) |
| 0.4 | 0.4.1 (2026-08-03), 0.4.0 (2026-07-31) | [changelog/0.4.md](changelog/0.4.md) |
| 0.3 | 0.3.1 (2026-07-31), 0.3.0 (2026-07-30) | [changelog/0.3.md](changelog/0.3.md) |
| 0.2 | 0.2.8 (2026-07-28), 0.2.7 (2026-07-28), 0.2.6 (2026-07-25), 0.2.5 (2026-04-15), 0.2.4 (2026-04-13), 0.2.3 (2026-04-12), 0.2.2 (2026-04-12), 0.2.1 (2026-04-12), 0.2.0 (2026-04-11) | [changelog/0.2.md](changelog/0.2.md) |
| 0.1 | 0.1.0 (2026-04-10) | [changelog/0.1.md](changelog/0.1.md) |

[Unreleased]: https://github.com/VitalyVorobyev/viva-genicam/compare/v0.13.1...HEAD
