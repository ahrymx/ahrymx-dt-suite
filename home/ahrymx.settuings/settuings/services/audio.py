"""Audio service managing volume, mute, and audio devices (PipeWire / PulseAudio)."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import time

from settuings.core.models import AppAudioStream, AudioDevice, AudioState
from settuings.services.lazy import LazyState

logger = logging.getLogger(__name__)

_MOCK_OUTPUT_DEVICES: list[AudioDevice] = [
    AudioDevice(
        id="sink-1",
        name="Built-in Audio (Speakers)",
        description="Family 17h/19h HD Audio Controller",
        is_default=True,
        volume=65,
        is_muted=False,
        is_sink=True,
    ),
    AudioDevice(
        id="sink-2",
        name="Sony WH-1000XM4 (Bluetooth)",
        description="Wireless Noise-Cancelling Headphones",
        is_default=False,
        volume=70,
        is_muted=False,
        is_sink=True,
    ),
    AudioDevice(
        id="sink-3",
        name="HDMI / DisplayPort Audio",
        description="External Monitor Digital Audio",
        is_default=False,
        volume=50,
        is_muted=False,
        is_sink=True,
    ),
]

_MOCK_INPUT_DEVICES: list[AudioDevice] = [
    AudioDevice(
        id="source-1",
        name="Internal Microphone",
        description="Built-in Dual Microphone Array",
        is_default=True,
        volume=80,
        is_muted=False,
        is_sink=False,
    ),
    AudioDevice(
        id="source-2",
        name="WH-1000XM4 Hands-Free Headset Mic",
        description="Bluetooth Headset Microphone",
        is_default=False,
        volume=60,
        is_muted=False,
        is_sink=False,
    ),
]

_MOCK_APP_STREAMS: list[AppAudioStream] = [
    AppAudioStream(
        id="stream-1",
        name="Firefox",
        description="YouTube - Video Playback",
        volume=85,
        is_muted=False,
        icon="firefox",
        sink_id="sink-1",
    ),
    AppAudioStream(
        id="stream-2",
        name="Spotify",
        description="Music Player",
        volume=60,
        is_muted=False,
        icon="spotify",
        sink_id="sink-1",
    ),
    AppAudioStream(
        id="stream-3",
        name="Discord",
        description="Voice Channel",
        volume=90,
        is_muted=False,
        icon="discord",
        sink_id="sink-1",
    ),
]


class AudioService:
    """Manages audio volume and endpoints using pactl, wpctl, or simulated fallback."""

    # The first read runs pactl or wpctl -- six processes on a PipeWire box.
    # Nothing here does that until something asks; see services/lazy.py.
    _state = LazyState()

    def __init__(self, mock: bool = False):
        self._mock = mock
        self._backend_type = "mock" if mock else self._detect_backend()
        self._last_update: float = 0.0

        if self._mock:
            self._state = self._init_mock_state()
        else:
            self._state = AudioState(
                master_volume=65,
                is_muted=False,
                input_volume=80,
                input_muted=False,
                output_devices=[],
                input_devices=[],
                active_output_id="",
                active_input_id="",
                app_streams=[],
            )

    def _load_state(self) -> None:
        if self._mock:
            return
        self._refresh_from_backend()
        # A machine with a sound server that reports no sinks at all is more
        # usefully shown as the demo device list than as an empty screen, which
        # is what the constructor used to decide.
        if not self._state.output_devices:
            self._state = self._init_mock_state()
            self._backend_type = "mock"

    def _init_mock_state(self) -> AudioState:
        outputs = [d.model_copy() for d in _MOCK_OUTPUT_DEVICES]
        inputs = [d.model_copy() for d in _MOCK_INPUT_DEVICES]
        apps = [s.model_copy() for s in _MOCK_APP_STREAMS]
        return AudioState(
            master_volume=65,
            is_muted=False,
            input_volume=80,
            input_muted=False,
            output_devices=outputs,
            input_devices=inputs,
            active_output_id=outputs[0].id if outputs else "",
            active_input_id=inputs[0].id if inputs else "",
            app_streams=apps,
        )

    def _detect_backend(self) -> str:
        if shutil.which("pactl"):
            return "pactl"
        if shutil.which("wpctl"):
            return "wpctl"
        return "mock"

    @property
    def backend_type(self) -> str:
        return self._backend_type

    def get_state(self, force_refresh: bool = False) -> AudioState:
        """Fetch current audio state."""
        if self._mock or self._backend_type == "mock":
            return self._state

        now = time.time()
        if not force_refresh and (now - self._last_update < 1.0):
            return self._state

        self._refresh_from_backend()
        return self._state

    def _refresh_from_backend(self) -> None:
        """Ask the sound server, falling back to the other client if one fails."""
        self._last_update = time.time()

        if self._backend_type == "pactl":
            success = self._update_from_pactl()
            if not success and shutil.which("wpctl"):
                self._backend_type = "wpctl"
                self._update_from_wpctl()
        elif self._backend_type == "wpctl":
            success = self._update_from_wpctl()
            if not success and shutil.which("pactl"):
                self._backend_type = "pactl"
                self._update_from_pactl()

    def _update_from_pactl(self) -> bool:
        try:
            default_sink: str | None = None
            default_source: str | None = None

            # 1. Default sink / source
            res = subprocess.run(
                ["pactl", "get-default-sink"],
                capture_output=True,
                text=True,
                timeout=1.0,
            )
            if res.returncode == 0 and res.stdout.strip():
                default_sink = res.stdout.strip()

            res = subprocess.run(
                ["pactl", "get-default-source"],
                capture_output=True,
                text=True,
                timeout=1.0,
            )
            if res.returncode == 0 and res.stdout.strip():
                default_source = res.stdout.strip()

            if not default_sink or not default_source:
                res_info = subprocess.run(
                    ["pactl", "info"],
                    capture_output=True,
                    text=True,
                    timeout=1.0,
                )
                if res_info.returncode == 0:
                    if not default_sink:
                        m = re.search(r"^\s*Default Sink:\s+(.+)$", res_info.stdout, re.M)
                        if m:
                            default_sink = m.group(1).strip()
                    if not default_source:
                        m = re.search(r"^\s*Default Source:\s+(.+)$", res_info.stdout, re.M)
                        if m:
                            default_source = m.group(1).strip()

            # 2. Sinks
            sinks: list[AudioDevice] = []
            try:
                res_sinks_json = subprocess.run(
                    ["pactl", "--format=json", "list", "sinks"],
                    capture_output=True,
                    text=True,
                    timeout=1.5,
                )
                if res_sinks_json.returncode == 0 and res_sinks_json.stdout.strip():
                    data = json.loads(res_sinks_json.stdout)
                    if isinstance(data, list):
                        sinks = self._parse_pactl_json_devices(data, is_sink=True, default_id=default_sink)
            except Exception as e:
                logger.debug("pactl json list sinks failed: %s", e)

            if not sinks:
                try:
                    res_sinks_plain = subprocess.run(
                        ["pactl", "list", "sinks"],
                        capture_output=True,
                        text=True,
                        timeout=1.5,
                    )
                    if res_sinks_plain.returncode == 0 and res_sinks_plain.stdout.strip():
                        sinks = self._parse_pactl_plain_devices(
                            res_sinks_plain.stdout, is_sink=True, default_id=default_sink
                        )
                except Exception as e:
                    logger.debug("pactl plain list sinks failed: %s", e)

            # 3. Sources
            sources: list[AudioDevice] = []
            try:
                res_sources_json = subprocess.run(
                    ["pactl", "--format=json", "list", "sources"],
                    capture_output=True,
                    text=True,
                    timeout=1.5,
                )
                if res_sources_json.returncode == 0 and res_sources_json.stdout.strip():
                    data = json.loads(res_sources_json.stdout)
                    if isinstance(data, list):
                        sources = self._parse_pactl_json_devices(
                            data, is_sink=False, default_id=default_source
                        )
            except Exception as e:
                logger.debug("pactl json list sources failed: %s", e)

            if not sources:
                try:
                    res_sources_plain = subprocess.run(
                        ["pactl", "list", "sources"],
                        capture_output=True,
                        text=True,
                        timeout=1.5,
                    )
                    if res_sources_plain.returncode == 0 and res_sources_plain.stdout.strip():
                        sources = self._parse_pactl_plain_devices(
                            res_sources_plain.stdout, is_sink=False, default_id=default_source
                        )
                except Exception as e:
                    logger.debug("pactl plain list sources failed: %s", e)

            if sinks:
                self._state.output_devices = sinks
                active_sink = next((s for s in sinks if s.is_default), None)
                if not active_sink and self._state.active_output_id:
                    active_sink = next(
                        (s for s in sinks if s.id == self._state.active_output_id), None
                    )
                if not active_sink:
                    active_sink = sinks[0]
                    active_sink.is_default = True

                self._state.active_output_id = active_sink.id
                self._state.master_volume = active_sink.volume
                self._state.is_muted = active_sink.is_muted

            if sources:
                self._state.input_devices = sources
                active_source = next((s for s in sources if s.is_default), None)
                if not active_source and self._state.active_input_id:
                    active_source = next(
                        (s for s in sources if s.id == self._state.active_input_id), None
                    )
                if not active_source:
                    active_source = sources[0]
                    active_source.is_default = True

                self._state.active_input_id = active_source.id
                self._state.input_volume = active_source.volume
                self._state.input_muted = active_source.is_muted

            if not sinks and default_sink:
                try:
                    res_vol = subprocess.run(
                        ["pactl", "get-sink-volume", "@DEFAULT_SINK@"],
                        capture_output=True,
                        text=True,
                        timeout=1.0,
                    )
                    m = re.search(r"/\s*(\d+)%\s*/", res_vol.stdout)
                    if m:
                        self._state.master_volume = int(m.group(1))
                except Exception as e:
                    logger.debug("Failed reading pactl volume: %s", e)

            # 4. Sink inputs (application audio streams)
            app_streams: list[AppAudioStream] = []
            try:
                res_inputs_json = subprocess.run(
                    ["pactl", "--format=json", "list", "sink-inputs"],
                    capture_output=True,
                    text=True,
                    timeout=1.5,
                )
                if res_inputs_json.returncode == 0 and res_inputs_json.stdout.strip():
                    data = json.loads(res_inputs_json.stdout)
                    if isinstance(data, list):
                        app_streams = self._parse_pactl_json_sink_inputs(data)
            except Exception as e:
                logger.debug("pactl json list sink-inputs failed: %s", e)

            if not app_streams:
                try:
                    res_inputs_plain = subprocess.run(
                        ["pactl", "list", "sink-inputs"],
                        capture_output=True,
                        text=True,
                        timeout=1.5,
                    )
                    if res_inputs_plain.returncode == 0 and res_inputs_plain.stdout.strip():
                        app_streams = self._parse_pactl_plain_sink_inputs(res_inputs_plain.stdout)
                except Exception as e:
                    logger.debug("pactl plain list sink-inputs failed: %s", e)

            self._state.app_streams = app_streams

            return bool(sinks or sources)
        except Exception as e:
            logger.debug("Failed reading pactl: %s", e)
            return False

    def _parse_pactl_json_devices(
        self,
        items: list[dict],
        is_sink: bool,
        default_id: str | None = None,
    ) -> list[AudioDevice]:
        devices: list[AudioDevice] = []
        for item in items:
            if not isinstance(item, dict):
                continue

            name = str(item.get("name", "")).strip()
            props = item.get("properties", {}) or {}

            # Filter out monitor sources for microphones/input devices
            if not is_sink:
                if (
                    name.endswith(".monitor")
                    or props.get("device.class") == "monitor"
                    or item.get("monitor_of_sink") is not None
                    or str(item.get("description", "")).lower().startswith("monitor of")
                ):
                    continue

            dev_id = name or str(item.get("index", ""))
            if not dev_id:
                continue

            display_name = (
                item.get("description")
                or props.get("device.description")
                or dev_id
            )
            card_desc = (
                props.get("device.product.name")
                or props.get("alsa.card_name")
                or display_name
            )

            # Extract volume percentage
            vols: list[int] = []
            vol_data = item.get("volume", {})
            if isinstance(vol_data, dict):
                for ch in vol_data.values():
                    if isinstance(ch, dict):
                        if "value_percent" in ch:
                            val_str = str(ch["value_percent"]).rstrip("%").strip()
                            try:
                                vols.append(int(val_str))
                            except ValueError:
                                pass
                        elif "value" in ch:
                            try:
                                vols.append(int(round(float(ch["value"]) * 100.0 / 65536.0)))
                            except (ValueError, TypeError):
                                pass
                    elif isinstance(ch, (int, float)):
                        vols.append(int(round(float(ch) * 100.0 / 65536.0)))
            elif isinstance(vol_data, list):
                for ch in vol_data:
                    if isinstance(ch, dict) and "value_percent" in ch:
                        val_str = str(ch["value_percent"]).rstrip("%").strip()
                        try:
                            vols.append(int(val_str))
                        except ValueError:
                            pass
            volume = max(0, min(100, max(vols))) if vols else 50
            is_muted = bool(item.get("mute", False))

            is_default = bool(
                default_id
                and (
                    dev_id == default_id
                    or str(item.get("index")) == default_id
                    or name == default_id
                )
            )

            devices.append(
                AudioDevice(
                    id=dev_id,
                    name=display_name,
                    description=card_desc,
                    is_default=is_default,
                    volume=volume,
                    is_muted=is_muted,
                    is_sink=is_sink,
                )
            )
        return devices

    def _parse_pactl_plain_devices(
        self,
        text: str,
        is_sink: bool,
        default_id: str | None = None,
    ) -> list[AudioDevice]:
        devices: list[AudioDevice] = []
        pattern = r"(?:Sink|Source)\s+#\d+"
        blocks = re.split(r"\n(?=" + pattern + r")", text.strip())

        for block in blocks:
            if not block.strip():
                continue

            idx_m = re.search(r"(?:Sink|Source)\s+#(\d+)", block)
            idx_str = idx_m.group(1) if idx_m else ""

            name_m = re.search(r"^\s*Name:\s+(.+)$", block, re.M)
            if not name_m:
                continue
            dev_name = name_m.group(1).strip()

            if not is_sink:
                if (
                    dev_name.endswith(".monitor")
                    or "Monitor of Sink:" in block
                    or re.search(r"device\.class\s*=\s*\"monitor\"", block)
                ):
                    continue

            desc_m = re.search(r"^\s*Description:\s+(.+)$", block, re.M)
            display_name = desc_m.group(1).strip() if desc_m else dev_name

            prod_m = re.search(r"device\.product\.name\s*=\s*\"([^\"]+)\"", block) or re.search(
                r"alsa\.card_name\s*=\s*\"([^\"]+)\"", block
            )
            card_desc = prod_m.group(1).strip() if prod_m else display_name

            mute_m = re.search(r"^\s*Mute:\s+(yes|no)", block, re.M)
            is_muted = mute_m.group(1) == "yes" if mute_m else False

            vol_m = re.search(r"^\s*Volume:\s+(.+)$", block, re.M)
            volume = 50
            if vol_m:
                pcts = re.findall(r"(\d+)%", vol_m.group(1))
                if pcts:
                    volume = max(0, min(100, max(int(p) for p in pcts)))

            is_default = bool(
                default_id
                and (
                    dev_name == default_id
                    or idx_str == default_id
                )
            )

            devices.append(
                AudioDevice(
                    id=dev_name,
                    name=display_name,
                    description=card_desc,
                    is_default=is_default,
                    volume=volume,
                    is_muted=is_muted,
                    is_sink=is_sink,
                )
            )
        return devices

    def _parse_pactl_json_sink_inputs(self, items: list[dict]) -> list[AppAudioStream]:
        streams: list[AppAudioStream] = []
        for item in items:
            if not isinstance(item, dict):
                continue

            stream_id = str(item.get("index", ""))
            if not stream_id:
                continue

            props = item.get("properties", {}) or {}
            app_name = (
                props.get("application.name")
                or props.get("application.process.binary")
                or props.get("node.name")
                or item.get("name")
                or f"Stream #{stream_id}"
            )
            media_name = props.get("media.name") or ""
            desc = media_name if media_name and media_name != app_name else (props.get("application.process.binary") or "")
            if desc == app_name:
                desc = ""

            icon = props.get("application.icon_name") or ""
            sink_id = str(item.get("sink", ""))

            vols: list[int] = []
            vol_data = item.get("volume", {})
            if isinstance(vol_data, dict):
                for ch in vol_data.values():
                    if isinstance(ch, dict):
                        if "value_percent" in ch:
                            val_str = str(ch["value_percent"]).rstrip("%").strip()
                            try:
                                vols.append(int(val_str))
                            except ValueError:
                                pass
                        elif "value" in ch:
                            try:
                                vols.append(int(round(float(ch["value"]) * 100.0 / 65536.0)))
                            except (ValueError, TypeError):
                                pass
                    elif isinstance(ch, (int, float)):
                        vols.append(int(round(float(ch) * 100.0 / 65536.0)))
            elif isinstance(vol_data, list):
                for ch in vol_data:
                    if isinstance(ch, dict) and "value_percent" in ch:
                        val_str = str(ch["value_percent"]).rstrip("%").strip()
                        try:
                            vols.append(int(val_str))
                        except ValueError:
                            pass
            volume = max(0, min(100, max(vols))) if vols else 100
            is_muted = bool(item.get("mute", False))
            is_corked = bool(
                item.get("corked") is True
                or str(item.get("corked", "")).lower() in ("yes", "true", "1")
            )

            streams.append(
                AppAudioStream(
                    id=stream_id,
                    name=app_name,
                    description=desc,
                    volume=volume,
                    is_muted=is_muted,
                    is_corked=is_corked,
                    icon=icon,
                    sink_id=sink_id,
                )
            )
        return self._filter_active_streams(streams)

    def _parse_pactl_plain_sink_inputs(self, text: str) -> list[AppAudioStream]:
        streams: list[AppAudioStream] = []
        pattern = r"Sink Input\s+#\d+"
        blocks = re.split(r"\n(?=" + pattern + r")", text.strip())

        for block in blocks:
            if not block.strip():
                continue

            idx_m = re.search(r"Sink Input\s+#(\d+)", block)
            if not idx_m:
                continue
            stream_id = idx_m.group(1)

            mute_m = re.search(r"^\s*Mute:\s+(yes|no)", block, re.M)
            is_muted = mute_m.group(1) == "yes" if mute_m else False

            cork_m = re.search(r"^\s*Corked:\s+(yes|no)", block, re.M)
            is_corked = cork_m.group(1).lower() == "yes" if cork_m else False

            vol_m = re.search(r"^\s*Volume:\s+(.+)$", block, re.M)
            volume = 100
            if vol_m:
                pcts = re.findall(r"(\d+)%", vol_m.group(1))
                if pcts:
                    volume = max(0, min(100, max(int(p) for p in pcts)))

            app_m = re.search(r'application\.name\s*=\s*"([^"]+)"', block)
            bin_m = re.search(r'application\.process\.binary\s*=\s*"([^"]+)"', block)
            node_m = re.search(r'node\.name\s*=\s*"([^"]+)"', block)
            media_m = re.search(r'media\.name\s*=\s*"([^"]+)"', block)
            icon_m = re.search(r'application\.icon_name\s*=\s*"([^"]+)"', block)
            sink_m = re.search(r"^\s*Sink:\s+(\d+)", block, re.M)

            app_name = (
                app_m.group(1)
                if app_m
                else (
                    bin_m.group(1)
                    if bin_m
                    else (node_m.group(1) if node_m else f"Stream #{stream_id}")
                )
            )
            media_name = media_m.group(1) if media_m else ""
            desc = media_name if media_name and media_name != app_name else (bin_m.group(1) if bin_m else "")
            if desc == app_name:
                desc = ""

            icon = icon_m.group(1) if icon_m else ""
            sink_id = sink_m.group(1) if sink_m else ""

            streams.append(
                AppAudioStream(
                    id=stream_id,
                    name=app_name,
                    description=desc,
                    volume=volume,
                    is_muted=is_muted,
                    is_corked=is_corked,
                    icon=icon,
                    sink_id=sink_id,
                )
            )
        return self._filter_active_streams(streams)

    @staticmethod
    def _filter_active_streams(streams: list[AppAudioStream]) -> list[AppAudioStream]:
        """Filter out idle corked streams and redundant generic placeholder streams."""
        # 1. Prefer uncorked (active) streams if any exist
        uncorked = [s for s in streams if not s.is_corked]
        candidates = uncorked if uncorked else streams

        # 2. Check which apps have specific, descriptive media streams
        # (e.g. "This explains everything.. - YouTube")
        generic_names = {"audiostream", "audiocallbackdriver", "audioipc server", "playback stream"}
        app_has_descriptive: set[str] = set()
        for s in candidates:
            desc_clean = (s.description or "").strip().lower()
            if desc_clean and desc_clean not in generic_names and desc_clean != s.name.strip().lower():
                app_has_descriptive.add(s.name.lower())

        filtered: list[AppAudioStream] = []
        for s in candidates:
            desc_clean = (s.description or "").strip().lower()
            is_placeholder = not desc_clean or desc_clean in generic_names or desc_clean == s.name.strip().lower()
            # If this app already has a descriptive stream, drop duplicate generic placeholder streams
            if s.name.lower() in app_has_descriptive and is_placeholder:
                continue
            filtered.append(s)

        return filtered

    def _update_from_wpctl(self) -> bool:
        try:
            res = subprocess.run(
                ["wpctl", "status"],
                capture_output=True,
                text=True,
                timeout=2.0,
            )
            if res.returncode != 0 or not res.stdout.strip():
                return False

            sinks, sources = self._parse_wpctl_status(res.stdout)
            streams = self._parse_wpctl_streams(res.stdout)
            self._state.app_streams = streams
            if sinks:
                self._state.output_devices = sinks
                active_sink = next((s for s in sinks if s.is_default), None)
                if not active_sink and self._state.active_output_id:
                    active_sink = next(
                        (s for s in sinks if s.id == self._state.active_output_id), None
                    )
                if not active_sink:
                    active_sink = sinks[0]
                    active_sink.is_default = True

                self._state.active_output_id = active_sink.id
                self._state.master_volume = active_sink.volume
                self._state.is_muted = active_sink.is_muted

            if sources:
                self._state.input_devices = sources
                active_source = next((s for s in sources if s.is_default), None)
                if not active_source and self._state.active_input_id:
                    active_source = next(
                        (s for s in sources if s.id == self._state.active_input_id), None
                    )
                if not active_source:
                    active_source = sources[0]
                    active_source.is_default = True

                self._state.active_input_id = active_source.id
                self._state.input_volume = active_source.volume
                self._state.input_muted = active_source.is_muted

            # Update default sink volume directly if possible
            try:
                res_vol = subprocess.run(
                    ["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"],
                    capture_output=True,
                    text=True,
                    timeout=1.0,
                )
                if res_vol.returncode == 0:
                    match = re.search(r"Volume:\s+([0-9.]+)", res_vol.stdout)
                    if match:
                        self._state.master_volume = int(round(float(match.group(1)) * 100))
                    self._state.is_muted = "[MUTED]" in res_vol.stdout
            except Exception:
                pass

            return bool(sinks or sources)
        except Exception as e:
            logger.debug("Failed reading wpctl: %s", e)
            return False

    def _parse_wpctl_status(
        self, text: str
    ) -> tuple[list[AudioDevice], list[AudioDevice]]:
        sinks: list[AudioDevice] = []
        sources: list[AudioDevice] = []
        current_section: str | None = None

        for raw_line in text.splitlines():
            line = raw_line.strip()
            if line.endswith("Sinks:") or line == "Sinks:":
                current_section = "sinks"
                continue
            elif line.endswith("Sources:") or line == "Sources:":
                current_section = "sources"
                continue
            elif (
                line.endswith(":")
                and not any(k in line for k in ("Sinks:", "Sources:"))
            ) or (current_section and re.search(r"^[├└─\s]+[A-Z][a-z]+.*:", line)):
                current_section = None
                continue

            if current_section in ("sinks", "sources"):
                match = re.search(
                    r"^\s*[│|]?\s*([*]?)\s*(\d+)\.\s+(.*?)(?:\s+\[vol:\s*([0-9.]+)(?:\s+(MUTED))?\])?$",
                    raw_line,
                )
                if match:
                    is_def = match.group(1) == "*"
                    dev_id = match.group(2)
                    dev_name = match.group(3).strip()
                    dev_name = re.sub(r"\s+\[.*\]$", "", dev_name).strip()
                    vol_str = match.group(4)
                    vol = int(round(float(vol_str) * 100)) if vol_str else 50
                    is_muted = match.group(5) == "MUTED"
                    is_sink = (current_section == "sinks")

                    device = AudioDevice(
                        id=dev_id,
                        name=dev_name,
                        description=dev_name,
                        is_default=is_def,
                        volume=vol,
                        is_muted=is_muted,
                        is_sink=is_sink,
                    )
                    if is_sink:
                        sinks.append(device)
                    else:
                        sources.append(device)

        return sinks, sources

    def _parse_wpctl_streams(self, text: str) -> list[AppAudioStream]:
        streams: list[AppAudioStream] = []
        current_section: str | None = None

        for raw_line in text.splitlines():
            line = raw_line.strip()
            if line.endswith("Streams:") or line == "Streams:":
                current_section = "streams"
                continue
            elif (
                line.endswith(":")
                and not any(k in line for k in ("Streams:",))
            ) or (current_section and re.search(r"^[├└─\s]+[A-Z][a-z]+.*:", line)):
                current_section = None
                continue

            if current_section == "streams":
                match = re.search(
                    r"^\s*[│|]?\s*([*]?)\s*(\d+)\.\s+(.*?)(?:\s+\[vol:\s*([0-9.]+)(?:\s+(MUTED))?\])?$",
                    raw_line,
                )
                if match:
                    dev_id = match.group(2)
                    dev_name = match.group(3).strip()
                    dev_name = re.sub(r"\s+\[.*\]$", "", dev_name).strip()
                    vol_str = match.group(4)
                    vol = int(round(float(vol_str) * 100)) if vol_str else 100
                    is_muted = match.group(5) == "MUTED"
                    is_corked = "[CORKED]" in raw_line or "[PAUSED]" in raw_line

                    streams.append(
                        AppAudioStream(
                            id=dev_id,
                            name=dev_name,
                            description="",
                            volume=vol,
                            is_muted=is_muted,
                            is_corked=is_corked,
                        )
                    )
        return self._filter_active_streams(streams)

    def set_master_volume(self, volume: int) -> None:
        clamped = max(0, min(100, volume))
        self._state.master_volume = clamped
        for dev in self._state.output_devices:
            if dev.id == self._state.active_output_id or dev.is_default:
                dev.volume = clamped

        if self._backend_type == "wpctl":
            target = self._state.active_output_id or "@DEFAULT_AUDIO_SINK@"
            try:
                res = subprocess.run(
                    ["wpctl", "set-volume", target, f"{clamped / 100:.2f}"],
                    check=False,
                    timeout=1.0,
                    capture_output=True,
                )
                if res.returncode != 0 and target != "@DEFAULT_AUDIO_SINK@":
                    subprocess.run(
                        ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{clamped / 100:.2f}"],
                        check=False,
                        timeout=1.0,
                    )
            except Exception as e:
                logger.error("wpctl set-volume error: %s", e)
        elif self._backend_type == "pactl":
            target = self._state.active_output_id or "@DEFAULT_SINK@"
            try:
                res = subprocess.run(
                    ["pactl", "set-sink-volume", target, f"{clamped}%"],
                    check=False,
                    timeout=1.0,
                    capture_output=True,
                )
                if res.returncode != 0 and target != "@DEFAULT_SINK@":
                    subprocess.run(
                        ["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{clamped}%"],
                        check=False,
                        timeout=1.0,
                    )
            except Exception as e:
                logger.error("pactl set-sink-volume error: %s", e)

    def set_master_mute(self, muted: bool) -> None:
        self._state.is_muted = muted
        for dev in self._state.output_devices:
            if dev.id == self._state.active_output_id or dev.is_default:
                dev.is_muted = muted

        if self._backend_type == "wpctl":
            target = self._state.active_output_id or "@DEFAULT_AUDIO_SINK@"
            try:
                res = subprocess.run(
                    ["wpctl", "set-mute", target, "1" if muted else "0"],
                    check=False,
                    timeout=1.0,
                    capture_output=True,
                )
                if res.returncode != 0 and target != "@DEFAULT_AUDIO_SINK@":
                    subprocess.run(
                        ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1" if muted else "0"],
                        check=False,
                        timeout=1.0,
                    )
            except Exception as e:
                logger.error("wpctl set-mute error: %s", e)
        elif self._backend_type == "pactl":
            target = self._state.active_output_id or "@DEFAULT_SINK@"
            try:
                res = subprocess.run(
                    ["pactl", "set-sink-mute", target, "1" if muted else "0"],
                    check=False,
                    timeout=1.0,
                    capture_output=True,
                )
                if res.returncode != 0 and target != "@DEFAULT_SINK@":
                    subprocess.run(
                        ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "1" if muted else "0"],
                        check=False,
                        timeout=1.0,
                    )
            except Exception as e:
                logger.error("pactl set-sink-mute error: %s", e)

    def set_input_volume(self, volume: int) -> None:
        clamped = max(0, min(100, volume))
        self._state.input_volume = clamped
        for dev in self._state.input_devices:
            if dev.id == self._state.active_input_id or dev.is_default:
                dev.volume = clamped

        if self._backend_type == "wpctl":
            target = self._state.active_input_id or "@DEFAULT_AUDIO_SOURCE@"
            try:
                res = subprocess.run(
                    ["wpctl", "set-volume", target, f"{clamped / 100:.2f}"],
                    check=False,
                    timeout=1.0,
                    capture_output=True,
                )
                if res.returncode != 0 and target != "@DEFAULT_AUDIO_SOURCE@":
                    subprocess.run(
                        ["wpctl", "set-volume", "@DEFAULT_AUDIO_SOURCE@", f"{clamped / 100:.2f}"],
                        check=False,
                        timeout=1.0,
                    )
            except Exception as e:
                logger.error("wpctl set-volume input error: %s", e)
        elif self._backend_type == "pactl":
            target = self._state.active_input_id or "@DEFAULT_SOURCE@"
            try:
                res = subprocess.run(
                    ["pactl", "set-source-volume", target, f"{clamped}%"],
                    check=False,
                    timeout=1.0,
                    capture_output=True,
                )
                if res.returncode != 0 and target != "@DEFAULT_SOURCE@":
                    subprocess.run(
                        ["pactl", "set-source-volume", "@DEFAULT_SOURCE@", f"{clamped}%"],
                        check=False,
                        timeout=1.0,
                    )
            except Exception as e:
                logger.error("pactl set-source-volume error: %s", e)

    def set_input_mute(self, muted: bool) -> None:
        self._state.input_muted = muted
        for dev in self._state.input_devices:
            if dev.id == self._state.active_input_id or dev.is_default:
                dev.is_muted = muted

        if self._backend_type == "wpctl":
            target = self._state.active_input_id or "@DEFAULT_AUDIO_SOURCE@"
            try:
                res = subprocess.run(
                    ["wpctl", "set-mute", target, "1" if muted else "0"],
                    check=False,
                    timeout=1.0,
                    capture_output=True,
                )
                if res.returncode != 0 and target != "@DEFAULT_AUDIO_SOURCE@":
                    subprocess.run(
                        ["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "1" if muted else "0"],
                        check=False,
                        timeout=1.0,
                    )
            except Exception as e:
                logger.error("wpctl set-mute input error: %s", e)
        elif self._backend_type == "pactl":
            target = self._state.active_input_id or "@DEFAULT_SOURCE@"
            try:
                res = subprocess.run(
                    ["pactl", "set-source-mute", target, "1" if muted else "0"],
                    check=False,
                    timeout=1.0,
                    capture_output=True,
                )
                if res.returncode != 0 and target != "@DEFAULT_SOURCE@":
                    subprocess.run(
                        ["pactl", "set-source-mute", "@DEFAULT_SOURCE@", "1" if muted else "0"],
                        check=False,
                        timeout=1.0,
                    )
            except Exception as e:
                logger.error("pactl set-source-mute error: %s", e)

    def set_active_output(self, device_id: str) -> None:
        self._state.active_output_id = device_id
        for dev in self._state.output_devices:
            dev.is_default = (dev.id == device_id)
            if dev.id == device_id:
                self._state.master_volume = dev.volume
                self._state.is_muted = dev.is_muted

        if self._backend_type == "pactl":
            try:
                subprocess.run(
                    ["pactl", "set-default-sink", device_id],
                    check=False,
                    timeout=1.0,
                )
            except Exception as e:
                logger.error("pactl set-default-sink error: %s", e)
        elif self._backend_type == "wpctl":
            try:
                subprocess.run(
                    ["wpctl", "set-default", device_id],
                    check=False,
                    timeout=1.0,
                )
            except Exception as e:
                logger.error("wpctl set-default error: %s", e)

    def set_active_input(self, device_id: str) -> None:
        self._state.active_input_id = device_id
        for dev in self._state.input_devices:
            dev.is_default = (dev.id == device_id)
            if dev.id == device_id:
                self._state.input_volume = dev.volume
                self._state.input_muted = dev.is_muted

        if self._backend_type == "pactl":
            try:
                subprocess.run(
                    ["pactl", "set-default-source", device_id],
                    check=False,
                    timeout=1.0,
                )
            except Exception as e:
                logger.error("pactl set-default-source error: %s", e)
        elif self._backend_type == "wpctl":
            try:
                subprocess.run(
                    ["wpctl", "set-default", device_id],
                    check=False,
                    timeout=1.0,
                )
            except Exception as e:
                logger.error("wpctl set-default error: %s", e)

    def set_app_volume(self, stream_id: str, volume: int) -> None:
        clamped = max(0, min(100, volume))
        for stream in self._state.app_streams:
            if stream.id == stream_id:
                stream.volume = clamped

        if self._backend_type == "wpctl":
            try:
                subprocess.run(
                    ["wpctl", "set-volume", stream_id, f"{clamped / 100:.2f}"],
                    check=False,
                    timeout=1.0,
                    capture_output=True,
                )
            except Exception as e:
                logger.error("wpctl set-volume for stream %s error: %s", stream_id, e)
        elif self._backend_type == "pactl":
            try:
                subprocess.run(
                    ["pactl", "set-sink-input-volume", stream_id, f"{clamped}%"],
                    check=False,
                    timeout=1.0,
                    capture_output=True,
                )
            except Exception as e:
                logger.error("pactl set-sink-input-volume error: %s", e)

    def set_app_mute(self, stream_id: str, muted: bool) -> None:
        for stream in self._state.app_streams:
            if stream.id == stream_id:
                stream.is_muted = muted

        if self._backend_type == "wpctl":
            try:
                subprocess.run(
                    ["wpctl", "set-mute", stream_id, "1" if muted else "0"],
                    check=False,
                    timeout=1.0,
                    capture_output=True,
                )
            except Exception as e:
                logger.error("wpctl set-mute for stream %s error: %s", stream_id, e)
        elif self._backend_type == "pactl":
            try:
                subprocess.run(
                    ["pactl", "set-sink-input-mute", stream_id, "1" if muted else "0"],
                    check=False,
                    timeout=1.0,
                    capture_output=True,
                )
            except Exception as e:
                logger.error("pactl set-sink-input-mute error: %s", e)

    def move_app_to_sink(self, stream_id: str, sink_id: str) -> None:
        for stream in self._state.app_streams:
            if stream.id == stream_id:
                stream.sink_id = sink_id

        if self._backend_type == "pactl":
            try:
                subprocess.run(
                    ["pactl", "move-sink-input", stream_id, sink_id],
                    check=False,
                    timeout=1.0,
                    capture_output=True,
                )
            except Exception as e:
                logger.error("pactl move-sink-input error: %s", e)

    def play_test_sound(self) -> None:
        """Play a brief test sound using system audio utilities."""
        if shutil.which("canberra-gtk-play"):
            try:
                subprocess.Popen(
                    ["canberra-gtk-play", "-i", "bell"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return
            except Exception:
                pass

        if shutil.which("paplay"):
            for sound_path in (
                "/usr/share/sounds/freedesktop/stereo/bell.oga",
                "/usr/share/sounds/freedesktop/stereo/complete.oga",
                "/usr/share/sounds/freedesktop/stereo/audio-volume-change.oga",
            ):
                if os.path.exists(sound_path):
                    try:
                        subprocess.Popen(
                            ["paplay", sound_path],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )
                        return
                    except Exception:
                        pass

        if shutil.which("pw-play"):
            for sound_path in (
                "/usr/share/sounds/freedesktop/stereo/bell.oga",
                "/usr/share/sounds/freedesktop/stereo/complete.oga",
            ):
                if os.path.exists(sound_path):
                    try:
                        subprocess.Popen(
                            ["pw-play", sound_path],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )
                        return
                    except Exception:
                        pass

