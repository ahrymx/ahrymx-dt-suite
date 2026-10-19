"""Unit tests for EDID-based HDR capability probing."""

from settuings.services.edid import (
    EDID_HEADER,
    parse_hdr_capability,
    probe_hdr_capability,
    read_edid,
)


def _cta_block(*data_blocks: bytes) -> bytes:
    """Build a 128-byte CTA-861 extension block around a data block collection."""
    collection = b"".join(data_blocks)
    dtd_offset = 4 + len(collection)
    block = bytes([0x02, 0x03, dtd_offset, 0x00]) + collection
    return block.ljust(128, b"\x00")


def _hdr_metadata_block(eotf: int, sm: int = 0x01, extra: bytes = b"") -> bytes:
    payload = bytes([0x06, eotf, sm]) + extra
    return bytes([(7 << 5) | len(payload)]) + payload


def _colorimetry_block(flags: int) -> bytes:
    payload = bytes([0x05, flags, 0x00])
    return bytes([(7 << 5) | len(payload)]) + payload


def _edid(*extensions: bytes) -> bytes:
    base = bytearray(EDID_HEADER.ljust(128, b"\x00"))
    base[126] = len(extensions)
    return bytes(base) + b"".join(extensions)


def _write_connector(drm_root, dir_name: str, edid: bytes | None) -> None:
    conn = drm_root / dir_name
    conn.mkdir(parents=True)
    (conn / "status").write_text("connected\n" if edid else "disconnected\n")
    # sysfs reports a zero length for this file but still serves the bytes.
    (conn / "edid").write_bytes(edid or b"")


def test_parse_hdr10_and_bt2020_with_luminance():
    # The bytes an LG 34WR50QC advertises: SDR gamma + ST 2084, BT.2020 RGB/YCC.
    edid = _edid(
        _cta_block(
            _colorimetry_block(0xC0),
            _hdr_metadata_block(0x05, 0x01, bytes([0x53, 0x53, 0x2E])),
        )
    )
    cap = parse_hdr_capability(edid)

    assert cap.supported is True
    assert cap.hdr10 is True
    assert cap.hlg is False
    assert cap.traditional_sdr is True
    assert cap.bt2020 is True
    assert cap.max_luminance_nits == 302
    assert cap.min_luminance_nits is not None and cap.min_luminance_nits < 1
    assert cap.eotfs == ["HDR10"]
    assert cap.summary == "HDR10 · BT.2020 · 302 nits"


def test_parse_hlg_only_and_sdr_only():
    hlg = parse_hdr_capability(_edid(_cta_block(_hdr_metadata_block(0x09))))
    assert hlg.supported is True
    assert hlg.eotfs == ["HLG"]
    assert hlg.bt2020 is False
    assert hlg.summary == "HLG"

    sdr = parse_hdr_capability(_edid(_cta_block(_colorimetry_block(0x00))))
    assert sdr.supported is False
    assert sdr.eotfs == []
    assert sdr.summary == "Not advertised by display EDID"


def test_parse_tolerates_missing_and_malformed_blocks():
    # No extension blocks at all
    assert parse_hdr_capability(_edid()).supported is False
    # Extension count claims a block that is not there
    truncated = bytearray(EDID_HEADER.ljust(128, b"\x00"))
    truncated[126] = 2
    assert parse_hdr_capability(bytes(truncated)).supported is False
    # Data block whose declared length runs past the end of the collection
    assert parse_hdr_capability(_edid(_cta_block(bytes([(7 << 5) | 20, 0x06])))).supported is False


def test_probe_reads_connector_by_output_name(tmp_path):
    drm = tmp_path / "drm"
    _write_connector(
        drm,
        "card1-DP-2",
        _edid(_cta_block(_colorimetry_block(0xC0), _hdr_metadata_block(0x05))),
    )
    _write_connector(drm, "card0-HDMI-A-1", None)

    cap = probe_hdr_capability("DP-2", drm)
    assert cap is not None and cap.hdr10 is True
    # Name matching ignores the card prefix and is case-insensitive
    assert probe_hdr_capability("dp-2", drm) is not None

    # Disconnected connector and unknown output are both 'unknown', not 'no HDR'
    assert probe_hdr_capability("HDMI-A-1", drm) is None
    assert probe_hdr_capability("DP-9", drm) is None
    assert read_edid("DP-9", drm) is None


def test_probe_rejects_garbage_edid(tmp_path):
    drm = tmp_path / "drm"
    _write_connector(drm, "card1-DP-1", b"\x01" * 256)
    assert probe_hdr_capability("DP-1", drm) is None
