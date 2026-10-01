"""Display EDID probing for HDR and wide colour gamut capability.

Compositors are an unreliable source for *display* capability: Sway only began
reporting HDR state in 1.11, and a compositor that cannot drive HDR says nothing
about the panel attached to it. The monitor itself advertises what it supports in
its EDID, which the kernel exposes per DRM connector at
``/sys/class/drm/<card>-<connector>/edid`` — readable regardless of compositor.

This module parses the CTA-861 extension blocks that matter for HDR:

* **HDR Static Metadata Data Block** (extended tag 0x06) — the supported
  electro-optical transfer functions. ST 2084 is HDR10; HLG is broadcast HDR.
* **Colorimetry Data Block** (extended tag 0x05) — BT.2020 wide gamut.
"""

from __future__ import annotations

import logging
from pathlib import Path

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

DRM_ROOT = Path("/sys/class/drm")

EDID_HEADER = b"\x00\xff\xff\xff\xff\xff\xff\x00"
_BLOCK_SIZE = 128
_CTA_EXT_TAG = 0x02
_EXTENDED_BLOCK_TAG = 7
_COLORIMETRY_EXT_TAG = 0x05
_HDR_METADATA_EXT_TAG = 0x06


class HdrCapability(BaseModel):
    """What a display advertises in its EDID about HDR and colour gamut."""

    traditional_sdr: bool = False  # ET_0: traditional gamma, SDR luminance range
    traditional_hdr: bool = False  # ET_1: traditional gamma, HDR luminance range
    hdr10: bool = False  # ET_2: SMPTE ST 2084 (HDR10)
    hlg: bool = False  # ET_3: Hybrid Log-Gamma
    bt2020: bool = False
    max_luminance_nits: int | None = None
    min_luminance_nits: float | None = None
    eotfs: list[str] = Field(default_factory=list)

    @property
    def supported(self) -> bool:
        """True when the panel advertises a real HDR transfer function."""
        return self.hdr10 or self.hlg or self.traditional_hdr

    @property
    def summary(self) -> str:
        """Compact description, e.g. 'HDR10 · BT.2020 · 302 nits'."""
        if not self.supported:
            return "Not advertised by display EDID"
        parts = [" / ".join(self.eotfs) or "HDR"]
        if self.bt2020:
            parts.append("BT.2020")
        if self.max_luminance_nits:
            parts.append(f"{self.max_luminance_nits} nits")
        return " · ".join(parts)


def connector_dir(output_name: str, drm_root: Path = DRM_ROOT) -> Path | None:
    """Locate the DRM connector directory for a compositor output name.

    Sway reuses the kernel connector names, so 'DP-2' lives at 'card1-DP-2'.
    """
    if not output_name:
        return None
    wanted = output_name.strip().lower()
    try:
        candidates = sorted(drm_root.glob("card*-*"))
    except OSError as exc:  # pragma: no cover - unreadable sysfs
        logger.debug("Cannot list DRM connectors in %s: %s", drm_root, exc)
        return None
    for path in candidates:
        _, _, connector = path.name.partition("-")
        if connector.lower() == wanted:
            return path
    return None


def read_edid(output_name: str, drm_root: Path = DRM_ROOT) -> bytes | None:
    """Read raw EDID bytes for an output, or None when unavailable.

    sysfs reports the EDID file as zero-length, so it must be read rather than
    stat-ed; a disconnected connector yields an empty read.
    """
    path = connector_dir(output_name, drm_root)
    if path is None:
        return None
    try:
        raw = (path / "edid").read_bytes()
    except OSError as exc:
        logger.debug("Cannot read EDID for %s: %s", output_name, exc)
        return None
    if len(raw) < _BLOCK_SIZE or not raw.startswith(EDID_HEADER):
        return None
    return raw


def _decode_max_luminance(code: int) -> int | None:
    """CTA-861.3 desired content luminance: 50 · 2^(code/32) cd/m²."""
    if code == 0:
        return None
    return round(50 * 2 ** (code / 32))


def _decode_min_luminance(code: int, max_nits: int | None) -> float | None:
    """CTA-861.3 minimum luminance, expressed as a fraction of the maximum."""
    if code == 0 or not max_nits:
        return None
    return round(max_nits * (code / 255) ** 2 / 100, 4)


def _cta_data_blocks(block: bytes) -> list[tuple[int, bytes]]:
    """Yield (tag, payload) pairs from a CTA-861 extension's data collection."""
    if len(block) < 4 or block[0] != _CTA_EXT_TAG:
        return []
    dtd_offset = block[2]
    # 0 means 'no DTDs'; 4 means 'no data block collection'.
    end = len(block) if dtd_offset == 0 else min(dtd_offset, len(block))
    blocks: list[tuple[int, bytes]] = []
    index = 4
    while index < end:
        header = block[index]
        if header == 0:  # padding
            break
        tag, length = header >> 5, header & 0x1F
        payload = block[index + 1 : index + 1 + length]
        if len(payload) < length:  # truncated block
            break
        blocks.append((tag, payload))
        index += 1 + length
    return blocks


def parse_hdr_capability(edid: bytes) -> HdrCapability:
    """Parse HDR and colorimetry capability out of raw EDID bytes."""
    cap = HdrCapability()
    extension_count = edid[126] if len(edid) > 126 else 0
    for i in range(extension_count):
        start = _BLOCK_SIZE * (i + 1)
        block = edid[start : start + _BLOCK_SIZE]
        if len(block) < _BLOCK_SIZE:
            break
        for tag, payload in _cta_data_blocks(block):
            if tag != _EXTENDED_BLOCK_TAG or not payload:
                continue
            ext_tag = payload[0]
            body = payload[1:]
            if ext_tag == _HDR_METADATA_EXT_TAG and body:
                eotf = body[0]
                cap.traditional_sdr = bool(eotf & 0x01)
                cap.traditional_hdr = bool(eotf & 0x02)
                cap.hdr10 = bool(eotf & 0x04)
                cap.hlg = bool(eotf & 0x08)
                if len(body) >= 3:
                    cap.max_luminance_nits = _decode_max_luminance(body[2])
                if len(body) >= 5:
                    cap.min_luminance_nits = _decode_min_luminance(body[4], cap.max_luminance_nits)
            elif ext_tag == _COLORIMETRY_EXT_TAG and body:
                # bit 7: BT.2020 RGB, bit 6: BT.2020 YCC, bit 5: BT.2020 cYCC
                cap.bt2020 = bool(body[0] & 0xE0)

    labels: list[str] = []
    if cap.hdr10:
        labels.append("HDR10")
    if cap.hlg:
        labels.append("HLG")
    if cap.traditional_hdr and not labels:
        labels.append("HDR (gamma)")
    cap.eotfs = labels
    return cap


def probe_hdr_capability(output_name: str, drm_root: Path = DRM_ROOT) -> HdrCapability | None:
    """Probe an output's HDR capability, or None when the EDID is unreadable."""
    edid = read_edid(output_name, drm_root)
    if edid is None:
        return None
    return parse_hdr_capability(edid)
