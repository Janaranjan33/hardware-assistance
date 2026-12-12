"""Safe, read-only Linux hardware inspection helpers."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any


def _run(command: list[str], timeout: int = 8) -> str:
    """Run only a fixed, allow-listed executable with no shell."""
    if not command or command[0] not in {
        "lscpu", "lsblk", "lspci", "dmidecode"
    }:
        raise ValueError("Command is not allow-listed")
    executable = shutil.which(command[0])
    if not executable:
        return ""
    try:
        result = subprocess.run(
            [executable, *command[1:]],
            capture_output=True, text=True, timeout=timeout, check=False
        )
        return result.stdout if result.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _read(path: str) -> str:
    try:
        return Path(path).read_text(errors="replace")
    except (OSError, PermissionError):
        return ""


def _bytes_to_gb(value: int) -> float:
    return round(value / (1024 ** 3), 1)


def get_memory() -> dict[str, Any]:
    """Read memory totals from /proc and optional DIMM data from dmidecode."""
    raw = _read("/proc/meminfo")
    values = {}
    for line in raw.splitlines():
        match = re.match(r"^(MemTotal|MemAvailable|SwapTotal|SwapFree):\s+(\d+)", line)
        if match:
            values[match.group(1)] = int(match.group(2)) * 1024

    total = values.get("MemTotal")
    available = values.get("MemAvailable")
    result: dict[str, Any] = {
        "installed_gb": _bytes_to_gb(total) if total else None,
        "available_gb": _bytes_to_gb(available) if available else None,
        "swap_total_gb": _bytes_to_gb(values["SwapTotal"]) if "SwapTotal" in values else None,
        "swap_free_gb": _bytes_to_gb(values["SwapFree"]) if "SwapFree" in values else None,
        "memory_slots": None,
        "used_slots": None,
        "maximum_capacity_gb": None,
        "modules": [],
        "slot_details_available": False,
    }

    # dmidecode commonly requires root. Never attempt privilege escalation.
    dmi = _run(["dmidecode", "--type", "memory"])
    if dmi:
        result["slot_details_available"] = True
        max_match = re.search(r"Maximum Capacity:\s*(\d+)\s*(GB|MB|TB)", dmi, re.I)
        if max_match:
            amount = float(max_match.group(1))
            unit = max_match.group(2).upper()
            result["maximum_capacity_gb"] = round(
                amount * {"MB": 1/1024, "GB": 1, "TB": 1024}[unit], 1
            )
        array_slots = re.search(r"Number Of Devices:\s*(\d+)", dmi, re.I)
        if array_slots:
            result["memory_slots"] = int(array_slots.group(1))
        devices = re.split(r"\n\s*Memory Device\s*\n", dmi)
        modules = []
        for block in devices[1:]:
            size = re.search(r"^\s*Size:\s*(.+)$", block, re.M)
            locator = re.search(r"^\s*Locator:\s*(.+)$", block, re.M)
            speed = re.search(r"^\s*Speed:\s*(.+)$", block, re.M)
            if size and size.group(1).strip().lower() not in {"no module installed", "unknown"}:
                modules.append({
                    "size": size.group(1).strip(),
                    "slot": locator.group(1).strip() if locator else "Unknown",
                    "speed": speed.group(1).strip() if speed else "Unknown",
                })
        result["modules"] = modules
        result["used_slots"] = len(modules)
        if result["memory_slots"] is None and modules:
            result["memory_slots"] = len(modules)
    return result


def get_cpu() -> dict[str, Any]:
    output = _run(["lscpu"])
    data = {}
    for line in output.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            data[key.strip()] = value.strip()
    return {
        "model": data.get("Model name") or data.get("Model"),
        "architecture": data.get("Architecture"),
        "cores": _to_int(data.get("Core(s) per socket")),
        "sockets": _to_int(data.get("Socket(s)")),
        "threads": _to_int(data.get("CPU(s)")),
        "vendor": data.get("Vendor ID"),
    }


def _to_int(value: str | None):
    try:
        return int(value) if value is not None else None
    except ValueError:
        return None


def get_storage() -> dict[str, Any]:
    output = _run(["lsblk", "-J", "-b", "-o", "NAME,TYPE,SIZE,ROTA,MODEL,MOUNTPOINT"])
    if not output:
        return {"devices": [], "available": False}
    try:
        parsed = json.loads(output)
    except json.JSONDecodeError:
        return {"devices": [], "available": False}
    devices = []
    for item in parsed.get("blockdevices", []):
        if item.get("type") != "disk":
            continue
        size = item.get("size")
        devices.append({
            "name": item.get("name"),
            "model": (item.get("model") or "").strip() or "Unknown",
            "size_gb": _bytes_to_gb(int(size)) if size else None,
            "kind": ("HDD" if item.get("rota") is True else
                     "SSD" if item.get("rota") is False else "Unknown"),
        })
    return {"devices": devices, "available": True}


def get_gpu() -> dict[str, Any]:
    output = _run(["lspci"])
    matches = []
    for line in output.splitlines():
        if re.search(r"VGA compatible controller|3D controller|Display controller", line, re.I):
            matches.append(line.split(": ", 1)[-1].strip())
    return {"devices": matches, "available": bool(output)}


def get_motherboard() -> dict[str, Any]:
    # DMI sysfs files are often readable without root; gracefully handle missing files.
    vendor = _read("/sys/class/dmi/id/board_vendor").strip() or None
    name = _read("/sys/class/dmi/id/board_name").strip() or None
    version = _read("/sys/class/dmi/id/board_version").strip() or None
    return {"vendor": vendor, "model": name, "version": version}


TOOLS = {
    "get_memory": get_memory,
    "get_cpu": get_cpu,
    "get_storage": get_storage,
    "get_gpu": get_gpu,
    "get_motherboard": get_motherboard,
}


def collect_all() -> dict[str, Any]:
    return {name.removeprefix("get_"): fn() for name, fn in TOOLS.items()}
