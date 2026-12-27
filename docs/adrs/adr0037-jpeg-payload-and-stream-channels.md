# ADR-0037: JPEG payloads, stream channel choice and a stream on a bound socket

**Status:** Accepted
**Date:** 2026-12-11

## Context

A GigE Vision device can send compressed images: GVSP payload type `0x0006`
is a JPEG, and `0x4006` a JPEG followed by chunk data. The stream engine
took only image payloads (`0x0001`/`0x4001`) and event data, so a device that
sends JPEG frames could not be received. Such a device is often a bridge that
re-sends USB cameras' MJPEG frames unchanged, and one bridge can present
several cameras as one device with one stream channel for each camera. The
engine always opened stream channel 0.

A receiver that handles each camera in its own process cannot share one
`Camera`: only one application may hold the control channel. One process must
hold it and write each channel's destination, while another process receives
the frames on a socket it bound itself.

## Decision

- **JPEG leader.** The GVSP leader of a JPEG payload carries, after the payload
  type, the timestamp (8 bytes), the payload data size (8 bytes), the timestamp
  tick frequency (8 bytes) and the data format (4 bytes, a PFNC code for the
  decoded image). The parser reads them into `GvspLeader::jpeg`; a leader too
  short for the payload data size is refused.
- **JPEG trailer.** The trailer of a JPEG payload is the generic trailer: it
  has no Size Y. With extended chunks, the chunk payload length and the chunk
  layout ID follow at offset 4.
- **Assembly.** A JPEG block is sized from the leader's payload data size,
  capped as an image's estimate is, and completes at its compressed length.
  Resend, extended IDs and incomplete delivery work as for an image.
- **Frames.** A JPEG `Frame` has `width` and `height` 0 and pixel format
  `Unknown(0)`: the leader carries no geometry. Its `data_format` holds the
  format the image decodes to, and `is_jpeg()` says what it is. Decoding is
  left to the application. With chunks, the JPEG is the first chunk, so up to
  3 bytes of padding may follow its end-of-image marker; decoders ignore them.
- **Stream channel.** `StreamOptions::channel` and Python
  `Camera.stream(channel=...)` open the given stream channel. The default, 0,
  keeps the earlier behaviour. A USB3 Vision camera has one stream, so a
  channel other than 0 is refused there.
- **Stream on a bound socket.** Python `listen_stream()` receives on a UDP
  socket it binds, with no camera connection, and reports the port as
  `FrameStream.local_port`. With the camera's address it takes only that
  address's datagrams and can ask for lost packets at the camera's GVCP port.
  Rust gains `FrameStream::from_socket_with_rcvbuf` for a socket receive buffer
  of a given size.
- **Firewall.** A stateful firewall on the host drops a stream that nothing on
  the host asked for. So a unicast stream reads `GevSCSP`, the port the camera
  streams from, and sends one byte there from the stream socket before the
  first test packet; `listen_stream(camera_stream_port=...)` sends it too. A
  camera that reads 0 or refuses the register gets no packet. A firewall forgets
  the port when nothing passes: Windows Firewall after 60 to 120 s. So the
  receive thread sends the byte again every 20 s while the stream is open.
- **Control port.** `DeviceInfo::control_port` holds the UDP port a device
  answers control requests on. It is 3956 for a device found by broadcast;
  `discover_ip_at` asks a device on another port, and the device keeps that
  port, which every connection then uses. Python `discover_ip(port=...)`,
  `GigeDeviceInfo.control_port` and `listen_stream(camera_port=...)` carry
  it. A test double can then run on a port the OS chose, so a test needs no
  fixed port and cannot reach a real camera by mistake.
- **Wheels.** The Python wheels are also built for Intel Macs
  (`x86_64-apple-darwin`) and Linux on ARM (`aarch64-unknown-linux-gnu`). A
  `wheels-v*` tag attaches the wheels and the sdist to a GitHub release of the
  repository, with the SHA-256 of each file, and uploads nothing to PyPI.

- **H.264.** Payload types `0x0008` and `0x4008` are received in the same way,
  with a leader that has the payload data size where a JPEG has the timestamp.
  `is_h264()` says what the frame is, and its `ts_dev` is `None`, so a receiver
  takes the time from a chunk. The data packets must have the generic packet
  format `0x03`. Wireshark's GVSP dissector also names a packet format `0x05`
  for H.264: such packets are still counted as unsupported, because no device
  that sends them was available.

## Consequences

**Positive:** A device that sends JPEG frames on several channels can be
received, either from one `Camera` or by one process for each channel. A
fork or a downstream project can pin wheels by URL and hash.

**Negative:** A JPEG frame has no width or height until the application
decodes it, and `to_rgb8()` refuses it. A `wheels-v*` release is separate
from the PyPI release and must be tagged on its own. `listen_stream()` writes
nothing to the camera, so the controlling process must write the channel's
destination and start acquisition.
