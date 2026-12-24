"""End-to-end streaming through the fake GigE camera."""

from __future__ import annotations

import numpy as np
import pytest

import viva_genicam as vg


@pytest.fixture()
def camera(fake_gige, loopback_iface):
    # Unicast to the fake's own address: a broadcast waits out its window.
    return vg.connect_gige(fake_gige.device_info(), iface=loopback_iface)


def test_single_frame(camera):
    with camera.stream(packet_size=1500) as frames:
        frame = frames.next_frame(timeout_ms=5000)
        assert frame is not None
        assert frame.width > 0
        assert frame.height > 0
        assert frame.pixel_format


def test_frame_to_numpy_shape(camera):
    expected_w = int(camera.get("Width"))
    expected_h = int(camera.get("Height"))
    with camera.stream(packet_size=1500) as frames:
        frame = frames.next_frame(timeout_ms=5000)
        arr = frame.to_numpy()
        assert isinstance(arr, np.ndarray)
        assert frame.width == expected_w
        assert frame.height == expected_h
        # Mono8 default → (H, W) uint8
        if frame.pixel_format.lower().startswith("mono8"):
            assert arr.shape == (expected_h, expected_w)
            assert arr.dtype == np.uint8


def test_iterate_multiple_frames(camera):
    received = 0
    with camera.stream(packet_size=1500) as frames:
        for frame in frames:
            received += 1
            if received >= 3:
                break
    assert received == 3


def test_stream_auto_iface_for_loopback(fake_gige):
    """Default `cam.stream()` with no iface should resolve via subnet match.

    For the loopback fake camera this should pick the lo/lo0 interface
    automatically — no need for the user to pass `iface=`.
    """
    cams = vg.discover(timeout_ms=1500, all=True)
    cam_info = next(c for c in cams if c.ip.startswith("127."))
    cam = vg.connect_gige(cam_info)  # no iface
    with cam.stream(packet_size=1500) as frames:
        frame = frames.next_frame(timeout_ms=5000)
        assert frame is not None


def test_auto_packet_size(camera):
    with camera.stream(auto_packet_size=True) as frames:
        frame = frames.next_frame(timeout_ms=5000)
        assert frame is not None


def test_auto_and_packet_size_conflict(camera):
    with pytest.raises(Exception, match="at most one"):
        with camera.stream(auto_packet_size=True, packet_size=1500):
            pass


def test_ts_host_is_none_until_calibrated(camera):
    """Without a clock fit there is no host time to give (backlog DOC-11).

    Every GigE frame used to carry the wall-clock time it was handed over,
    passed off as its device time mapped to the host.
    """
    with camera.stream(packet_size=1500) as frames:
        frame = frames.next_frame(timeout_ms=5000)
        assert frame.ts_host is None


def test_ts_host_follows_time_calibrate(camera):
    import time

    camera.time_calibrate(samples=4, interval_ms=10)
    with camera.stream(packet_size=1500) as frames:
        frame = frames.next_frame(timeout_ms=5000)
        assert frame.ts_host is not None
        assert abs(frame.ts_host - time.time()) < 5


def test_packet_delay_and_resend_options(camera):
    """``packet_delay_ns`` and ``resend`` reach ``open_stream``: a delay the
    fake converts to its ticks still streams, and so does a stream that never
    asks for lost packets."""
    with camera.stream(packet_size=1500, packet_delay_ns=2000, resend=False) as frames:
        frame = frames.next_frame(timeout_ms=5000)
        assert frame is not None


def _point_channel_0_at(camera, port: int, packet_size: int) -> None:
    """Write stream channel 0's destination as a controlling process would:
    `GevSCPHostPort` in the low 16 bits of 0x0D00, `GevSCPSPacketSize` in the
    low 16 bits of 0x0D04 and `GevSCDA` at 0x0D18 (bootstrap registers)."""
    camera.write_register(0x0D04, packet_size.to_bytes(4, "big"))
    camera.write_register(0x0D18, bytes([127, 0, 0, 1]))
    camera.write_register(0x0D00, port.to_bytes(4, "big"))


def test_listen_stream_receives_on_a_socket_it_binds(camera):
    """One process holds control, another binds the socket: the stream
    needs no camera connection, only the port the controller writes."""
    with vg.listen_stream(1500, bind="127.0.0.1", camera="127.0.0.1") as frames:
        port = frames.local_port
        assert port
        _point_channel_0_at(camera, port, 1500)
        camera.acquisition_start()
        try:
            frame = frames.next_frame(timeout_ms=5000)
        finally:
            camera.acquisition_stop()
    assert frame is not None
    assert frame.width == int(camera.get("Width"))
    assert not frame.is_jpeg
    assert frame.data_format is None


def test_listen_stream_on_a_fixed_port_reports_it():
    import socket

    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    probe.bind(("127.0.0.1", 0))
    free = probe.getsockname()[1]
    probe.close()
    with vg.listen_stream(1500, port=free, bind="127.0.0.1") as frames:
        assert frames.local_port == free


def test_listen_stream_refuses_resend_without_the_camera():
    with pytest.raises(vg.GenicamError):
        vg.listen_stream(1500, resend=True)


def _udp_socket():
    import socket

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    sock.settimeout(2)
    return sock


def test_a_stream_sends_one_packet_to_the_cameras_stream_port(camera):
    """`GevSCSP` (0x0D1C) names the port the camera streams from. One packet
    goes there from the stream socket, so a firewall lets the stream in."""
    with _udp_socket() as source:
        port = source.getsockname()[1]
        camera.write_register(0x0D1C, port.to_bytes(4, "big"))
        try:
            with camera.stream(auto_packet_size=True) as frames:
                assert source.recvfrom(16)[1] == ("127.0.0.1", frames.local_port)
        finally:
            camera.write_register(0x0D1C, bytes(4))


def test_a_closed_stream_port_does_not_stop_the_stream(camera):
    """A camera that streams from another port than `GevSCSP` says answers the
    packet with "port unreachable", which Windows reports on the stream socket."""
    with _udp_socket() as probe:
        closed = probe.getsockname()[1]
    camera.write_register(0x0D1C, closed.to_bytes(4, "big"))
    try:
        with camera.stream(auto_packet_size=True) as frames:
            assert frames.next_frame(timeout_ms=5000) is not None
    finally:
        camera.write_register(0x0D1C, bytes(4))


def test_listen_stream_sends_one_packet_to_the_cameras_stream_port():
    with _udp_socket() as source:
        port = source.getsockname()[1]
        with vg.listen_stream(
            1500, bind="127.0.0.1", camera="127.0.0.1", camera_stream_port=port
        ) as frames:
            assert source.recvfrom(16)[1] == ("127.0.0.1", frames.local_port)


def test_listen_stream_refuses_a_stream_port_without_the_camera():
    with pytest.raises(vg.GenicamError):
        vg.listen_stream(1500, camera_stream_port=50000)


def test_stream_on_channel_0_works_as_before(camera):
    """Channel 0 is the default and works as before."""
    with camera.stream(packet_size=1500, channel=0) as frames:
        assert frames.next_frame(timeout_ms=5000) is not None


def test_a_device_on_a_port_the_os_chose_is_found_controlled_and_streamed(
    loopback_iface,
):
    """A device that answers control requests on another port than 3956 (a
    test double on a port the OS chose) keeps that port from discovery to
    connection, and a listening stream asks it for lost packets there."""
    from viva_genicam.testing import FakeGigeCamera

    with FakeGigeCamera(width=320, height=240, fps=30, port=0) as fake:
        assert fake.port not in (0, 3956)
        found = vg.discover_ip(fake.ip, timeout_ms=1500, port=fake.port)
        assert found is not None
        assert found.control_port == fake.port
        assert fake.device_info().control_port == fake.port
        camera = vg.connect_gige(found, iface=loopback_iface)
        assert int(camera.get("Width")) == 320
        with vg.listen_stream(
            1500,
            bind="127.0.0.1",
            camera=fake.ip,
            resend=True,
            camera_port=fake.port,
        ) as frames:
            _point_channel_0_at(camera, frames.local_port, 1500)
            camera.acquisition_start()
            try:
                frame = frames.next_frame(timeout_ms=5000)
            finally:
                camera.acquisition_stop()
        assert frame is not None
        assert frame.width == 320


def test_discovery_reports_the_standard_control_port(fake_gige):
    found = vg.discover_ip(fake_gige.ip, timeout_ms=1500)
    assert found is not None
    assert found.control_port == 3956
    assert found.to_dict()["control_port"] == 3956
