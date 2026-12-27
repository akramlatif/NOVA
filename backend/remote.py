"""Device Pairing and Remote Execution Manager for NOVA."""

import time
import uuid
import secrets
from threading import Lock
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("nova.remote")

PAIRING_CODE_TTL_SECONDS = 300  # 5 minutes
DEVICE_OFFLINE_THRESHOLD_SECONDS = 35.0


class DeviceManager:
    """Manages paired Windows computers and remote execution dispatching."""

    def __init__(self, token_manager, audit_logger):
        self.token_manager = token_manager
        self.audit_logger = audit_logger

        # Ephemeral active pairing codes: code -> {expires_at, device_id, device_name}
        self._code_lock = Lock()
        self.pending_pairing_codes: Dict[str, Dict[str, Any]] = {}

        # Registered paired devices: device_id -> device dict
        self.paired_devices: Dict[str, Dict[str, Any]] = {}

        # Register the primary local Windows agent as the default device
        local_id = "local-agent-win11"
        self.paired_devices[local_id] = {
            "device_id": local_id,
            "device_name": "Local Windows PC",
            "os": "Windows 11",
            "status": "online",
            "paired_at": datetime.now(timezone.utc).isoformat(),
            "last_seen": time.time(),
            "ip_address": "127.0.0.1",
            "device_key": secrets.token_hex(24),
            "capabilities": ["desktop_automation", "browser_automation", "filesystem", "voice", "system_monitor"],
        }

    def generate_pairing_code(self, device_id: Optional[str] = None, device_name: str = "Windows PC") -> str:
        """Generate a five-minute code and reserve its device identity."""
        with self._code_lock:
            now = time.time()
            self.pending_pairing_codes = {
                c: info for c, info in self.pending_pairing_codes.items() if info["expires_at"] > now
            }
            code = "NOVA-" + secrets.token_hex(4).upper()
            while code in self.pending_pairing_codes:
                code = "NOVA-" + secrets.token_hex(4).upper()
            self.pending_pairing_codes[code] = {
                "device_id": device_id or str(uuid.uuid4()),
                "device_name": device_name,
                "expires_at": now + PAIRING_CODE_TTL_SECONDS,
            }
            return code

    def confirm_pairing(self, code: str, client_ip: str) -> Optional[Tuple[Dict[str, Any], str]]:
        """Consume a code exactly once, even across simultaneous requests."""
        with self._code_lock:
            info = self.pending_pairing_codes.pop(code.strip().upper(), None)
            now = time.time()
        if not info or info["expires_at"] <= now:
            reason = "code_expired" if info else "invalid_code"
            self.audit_logger.log("DEVICE_PAIR_FAILED", "unknown", client_ip, False, {"reason": reason})
            return None

        dev_id = info["device_id"]
        dev_name = info["device_name"]

        # Register or update paired device
        device_entry = {
            "device_id": dev_id,
            "device_name": dev_name,
            "os": "Windows 11",
            "status": "online",
            "paired_at": datetime.now(timezone.utc).isoformat(),
            "last_seen": now,
            "ip_address": client_ip,
            "device_key": secrets.token_hex(24),
            "capabilities": ["desktop_automation", "browser_automation", "filesystem", "system_monitor"],
        }
        self.paired_devices[dev_id] = device_entry

        # Issue short-lived access token for the paired device
        token = self.token_manager.create_token({
            "sub": dev_id,
            "device_name": dev_name,
            "role": "paired_device",
        })

        self.audit_logger.log("DEVICE_PAIRED", dev_id, client_ip, True, {"device_name": dev_name})
        return device_entry, token

    def record_heartbeat(self, device_id: str) -> bool:
        """Update last seen timestamp for a paired device."""
        if device_id in self.paired_devices:
            self.paired_devices[device_id]["last_seen"] = time.time()
            self.paired_devices[device_id]["status"] = "online"
            return True
        return False

    def list_devices(self) -> List[Dict[str, Any]]:
        """List all paired devices and dynamically compute online/offline status."""
        now = time.time()
        results = []
        for dev in self.paired_devices.values():
            is_online = (now - dev.get("last_seen", 0)) < DEVICE_OFFLINE_THRESHOLD_SECONDS
            results.append({
                "device_id": dev["device_id"],
                "device_name": dev["device_name"],
                "os": dev["os"],
                "status": "online" if is_online else "offline",
                "paired_at": dev["paired_at"],
                "last_seen_seconds_ago": int(now - dev.get("last_seen", 0)),
                "capabilities": dev.get("capabilities", []),
            })
        return results

    def get_device(self, device_id: str) -> Optional[Dict[str, Any]]:
        """Get info for a single device."""
        dev = self.paired_devices.get(device_id)
        if not dev:
            return None
        now = time.time()
        is_online = (now - dev.get("last_seen", 0)) < DEVICE_OFFLINE_THRESHOLD_SECONDS
        return {
            **dev,
            "status": "online" if is_online else "offline",
        }
