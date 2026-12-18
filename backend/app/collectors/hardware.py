"""Inventaire matériel (MOD-002, MOD-009)."""
from __future__ import annotations

import re

from ..core.runner import run
from ..schemas.common import CollectStatus, Module
from .base import CollectContext, Collector, CollectorOutput

_DMI_FIELDS = {
    "sys_vendor": ("system", "vendor"),
    "product_name": ("system", "model"),
    "product_version": ("system", "version"),
    "board_vendor": ("motherboard", "vendor"),
    "board_name": ("motherboard", "model"),
    "board_version": ("motherboard", "version"),
    "bios_vendor": ("firmware", "vendor"),
    "bios_version": ("firmware", "version"),
    "bios_date": ("firmware", "date"),
    "chassis_type": ("system", "chassis_type"),
}
_PLACEHOLDERS = {"", "to be filled by o.e.m.", "default string", "not specified", "system product name", "none"}

_CHASSIS = {"3": "desktop", "4": "desktop", "6": "desktop", "7": "desktop", "8": "portable",
            "9": "laptop", "10": "laptop", "13": "all-in-one", "14": "laptop", "31": "convertible",
            "32": "detachable", "35": "mini-pc", "17": "server", "23": "server"}


def parse_lspci_mm(text: str) -> list[dict[str, str]]:
    """Parse ``lspci -mm -nn`` : champs entre guillemets."""
    devices = []
    for line in text.splitlines():
        parts = re.findall(r'"([^"]*)"|(\S+)', line)
        fields = [a or b for a, b in parts]
        if len(fields) < 4:
            continue
        devices.append({"slot": fields[0], "class": fields[1], "vendor": fields[2], "device": fields[3]})
    return devices


def efi_mode(ctx: CollectContext) -> bool:
    return ctx.path("/sys/firmware/efi").exists()


class HardwareCollector(Collector):
    id = "hardware.inventory"
    module = Module.hardware

    def collect(self, ctx: CollectContext, out: CollectorOutput) -> None:
        components: dict[str, dict] = {}
        dmi_base = "/sys/class/dmi/id"
        if ctx.path(dmi_base).exists():
            for fname, (comp, prop) in _DMI_FIELDS.items():
                raw = ctx.read(f"{dmi_base}/{fname}")
                src = f"sysfs:{dmi_base}/{fname}"
                if raw is None:
                    out.missing(f"{comp}_{prop}", source=src, component=comp,
                                status=CollectStatus.unavailable)
                    continue
                val = raw if raw.lower() not in _PLACEHOLDERS else None
                if fname == "chassis_type" and val:
                    val = _CHASSIS.get(val, f"type {val}")
                q = None if val else "valeur générique fournie par le firmware"
                out.add(f"{comp}_{prop}", val, source=src, component=comp,
                        status=CollectStatus.ok if val else CollectStatus.unavailable, quality=q)
                if val:
                    components.setdefault(comp, {"type": comp, "properties": {}, "source": src})
                    components[comp]["properties"][prop] = val
        else:
            out.missing("system_vendor", source=f"sysfs:{dmi_base}", component="system",
                        status=CollectStatus.unavailable,
                        quality="DMI non exposé (VM, conteneur ou firmware sans SMBIOS)")

        uefi = efi_mode(ctx)
        out.add("firmware_mode", "uefi" if uefi else "bios/legacy", source="sysfs:/sys/firmware/efi",
                component="firmware")
        components.setdefault("firmware", {"type": "firmware", "properties": {}, "source": "sysfs"})
        components["firmware"]["properties"]["mode"] = "UEFI" if uefi else "BIOS/legacy"

        # Bus PCI
        pci = run(["lspci", "-mm", "-nn"])
        if pci.ok:
            devices = parse_lspci_mm(pci.stdout)
            out.add("pci_device_count", len(devices), unit="count", source="lspci -mm -nn", component="pci")
            out.data["pci_devices"] = devices
        else:
            out.missing("pci_device_count", source="lspci", component="pci", status=CollectStatus(pci.status.value),
                        quality=pci.stderr[:200] or None)

        usb = run(["lsusb"])
        if usb.ok:
            devs = [ln.split(": ", 1)[-1] for ln in usb.stdout.splitlines() if ln.strip()]
            out.add("usb_device_count", len(devs), unit="count", source="lsusb", component="usb")
            out.data["usb_devices"] = devs
        else:
            out.missing("usb_device_count", source="lsusb", component="usb", status=CollectStatus(usb.status.value))

        out.data["components"] = list(components.values())
