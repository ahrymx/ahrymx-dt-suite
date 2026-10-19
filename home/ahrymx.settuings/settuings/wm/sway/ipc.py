"""Direct UNIX socket and CLI IPC client for Sway / i3.

Sway uses the i3 IPC protocol over a UNIX domain socket (SWAYSOCK).
Format:
  - 6 bytes: 'i3-ipc'
  - 4 bytes unsigned integer: payload size (little endian)
  - 4 bytes unsigned integer: message type (little endian)
  - payload: JSON UTF-8 string
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import struct
import subprocess
from typing import Any

from settuings.core.exceptions import WMCommandError, WMNotAvailableError

IPC_MAGIC = b"i3-ipc"
IPC_HEADER_FORMAT = "<6sII"
IPC_HEADER_SIZE = struct.calcsize(IPC_HEADER_FORMAT)

# Message types
IPC_TYPE_RUN_COMMAND = 0
IPC_TYPE_GET_WORKSPACES = 1
IPC_TYPE_GET_OUTPUTS = 3
IPC_TYPE_GET_TREE = 4
IPC_TYPE_GET_VERSION = 7
IPC_TYPE_GET_CONFIG = 9
IPC_TYPE_GET_INPUTS = 100
IPC_TYPE_GET_SEATS = 101


class SwayIPCClient:
    """Client for Sway IPC communicating directly via UNIX domain socket or CLI."""

    def __init__(self, socket_path: str | None = None):
        self._socket_path = socket_path or os.environ.get("SWAYSOCK") or os.environ.get("I3SOCK")

    @property
    def socket_path(self) -> str | None:
        return self._socket_path

    def is_available(self) -> bool:
        """Check if Sway IPC socket exists or swaymsg CLI is available."""
        if self._socket_path and os.path.exists(self._socket_path):
            try:
                # Test connection
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                    s.settimeout(0.5)
                    s.connect(self._socket_path)
                    return True
            except OSError:
                pass
        return shutil.which("swaymsg") is not None

    def _send_ipc_socket(self, message_type: int, payload: str = "") -> Any:
        """Send a binary framed request over UNIX socket and return parsed JSON."""
        if not self._socket_path or not os.path.exists(self._socket_path):
            raise WMNotAvailableError("Sway socket path not found.")

        payload_bytes = payload.encode("utf-8")
        header = struct.pack(
            IPC_HEADER_FORMAT,
            IPC_MAGIC,
            len(payload_bytes),
            message_type,
        )

        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(2.0)
            sock.connect(self._socket_path)
            sock.sendall(header + payload_bytes)

            # Read response header
            resp_header = self._recv_exact(sock, IPC_HEADER_SIZE)
            magic, resp_len, resp_type = struct.unpack(IPC_HEADER_FORMAT, resp_header)
            if magic != IPC_MAGIC:
                raise WMCommandError("IPC", f"Invalid IPC magic received: {magic!r}")

            # Read payload
            resp_payload = self._recv_exact(sock, resp_len)
            data_str = resp_payload.decode("utf-8")
            if not data_str:
                return None
            return json.loads(data_str)

    def _recv_exact(self, sock: socket.socket, num_bytes: int) -> bytes:
        chunks: list[bytes] = []
        bytes_received = 0
        while bytes_received < num_bytes:
            chunk = sock.recv(min(num_bytes - bytes_received, 4096))
            if not chunk:
                raise ConnectionResetError("Socket closed prematurely while reading IPC data.")
            chunks.append(chunk)
            bytes_received += len(chunk)
        return b"".join(chunks)

    def _send_ipc_cli(self, command_or_type: str, is_type: bool = False) -> Any:
        """Fallback to swaymsg CLI if socket is unavailable or direct connection fails."""
        if not shutil.which("swaymsg"):
            raise WMNotAvailableError("Neither SWAYSOCK nor swaymsg CLI is available.")

        cmd = ["swaymsg", "-r"]
        if is_type:
            cmd.extend(["-t", command_or_type])
        else:
            cmd.append(command_or_type)

        try:
            res = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=True,
                timeout=3.0,
            )
            output = res.stdout.strip()
            return json.loads(output) if output else []
        except subprocess.CalledProcessError as e:
            raise WMCommandError(
                command_or_type, e.stderr.strip() or f"Process exited with {e.returncode}"
            ) from e
        except Exception as e:
            raise WMCommandError(command_or_type, str(e)) from e

    def query(self, message_type: int, cli_type_name: str, payload: str = "") -> Any:
        """Query Sway state using socket or swaymsg fallback."""
        if self._socket_path and os.path.exists(self._socket_path):
            try:
                return self._send_ipc_socket(message_type, payload)
            except Exception:
                # If socket fails, try CLI fallback
                pass
        return self._send_ipc_cli(cli_type_name, is_type=True)

    def run_command(self, command: str) -> list[dict[str, Any]]:
        """Run one or more commands in Sway."""
        if self._socket_path and os.path.exists(self._socket_path):
            try:
                res = self._send_ipc_socket(IPC_TYPE_RUN_COMMAND, command)
                if isinstance(res, list):
                    return res
                return [{"success": True}]
            except Exception:
                pass
        res = self._send_ipc_cli(command, is_type=False)
        if isinstance(res, list):
            return res
        return [{"success": True}]

    def get_outputs(self) -> list[dict[str, Any]]:
        return self.query(IPC_TYPE_GET_OUTPUTS, "get_outputs")

    def get_inputs(self) -> list[dict[str, Any]]:
        return self.query(IPC_TYPE_GET_INPUTS, "get_inputs")

    def get_workspaces(self) -> list[dict[str, Any]]:
        return self.query(IPC_TYPE_GET_WORKSPACES, "get_workspaces")

    def get_version(self) -> dict[str, Any]:
        return self.query(IPC_TYPE_GET_VERSION, "get_version")

    def get_tree(self) -> dict[str, Any]:
        return self.query(IPC_TYPE_GET_TREE, "get_tree")
