"""Stockage : disques, montages, espace, SMART / NVMe (MOD-005)."""
from __future__ import annotations

import json
import os

from ..core.runner import RunStatus, run
from ..schemas.common import CollectStatus, Module
from ..schemas.diagnostics import Profile
from .base import CollectContext, Collector, CollectorOutput

REAL_FS = {"ext2", "ext3", "ext4", "xfs", "btrfs", "f2fs", "vfat", "exfat", "ntfs", "ntfs3", "zfs", "jfs", "reiserfs"}
SKIP_DISK_PREFIX = ("loop", "ram", "zram", "sr", "fd")

# Attributs ATA retenus (identifiants standards, interprétation prudente)
ATA_ATTRS = {
    5: "smart_reallocated_sectors",
    187: "smart_reported_uncorrect",
    188: "smart_command_timeout",
    197: "smart_pending_sectors",
    198: "smart_offline_uncorrectable",
    199: "smart_udma_crc_errors",
}


def parse_mounts(text: str) -> list[dict[str, str]]:
    seen: set[str] = set()
    res = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        dev, mnt, fs, opts = parts[:4]
        mnt = mnt.replace("\\040", " ")
        if fs not in REAL_FS or mnt in seen or mnt.startswith("/snap/"):
            continue
        seen.add(mnt)
        res.append({"device": dev, "mountpoint": mnt, "fstype": fs, "readonly": "ro" in opts.split(",")})
    return res


def parse_smartctl_json(doc: dict) -> dict:
    """Extrait les indicateurs utiles d'une sortie ``smartctl -j``."""
    res: dict = {}
    if "smart_status" in doc and "passed" in doc["smart_status"]:
        res["smart_overall_passed"] = bool(doc["smart_status"]["passed"])
    temp = (doc.get("temperature") or {}).get("current")
    if temp is not None:
        res["disk_temperature"] = temp
    if "power_on_time" in doc:
        res["power_on_hours"] = doc["power_on_time"].get("hours")
    for attr in (doc.get("ata_smart_attributes") or {}).get("table", []):
        name = ATA_ATTRS.get(attr.get("id"))
        if name:
            raw = (attr.get("raw") or {}).get("value")
            res[name] = raw
    nv = doc.get("nvme_smart_health_information_log")
    if nv:
        res["nvme_critical_warning"] = nv.get("critical_warning")
        res["nvme_media_errors"] = nv.get("media_errors")
        res["nvme_percentage_used"] = nv.get("percentage_used")
        res["nvme_available_spare"] = nv.get("available_spare")
        res["nvme_available_spare_threshold"] = nv.get("available_spare_threshold")
        res["nvme_unsafe_shutdowns"] = nv.get("unsafe_shutdowns")
        if nv.get("temperature") is not None and "disk_temperature" not in res:
            res["disk_temperature"] = nv["temperature"]
    st = (doc.get("ata_smart_self_test_log") or {}).get("standard", {}).get("table") or []
    if st:
        last = st[0]
        res["last_selftest_passed"] = bool((last.get("status") or {}).get("passed", False))
    return res


_UNITS = {
    "disk_temperature": "degC", "power_on_hours": "h", "nvme_percentage_used": "%",
    "nvme_available_spare": "%", "nvme_available_spare_threshold": "%",
}


class StorageCollector(Collector):
    id = "storage.core"
    module = Module.storage

    def collect(self, ctx: CollectContext, out: CollectorOutput) -> None:
        # 1) Inventaire des blocs
        disks: list[dict] = []
        lb = run(["lsblk", "-J", "-b", "-o", "NAME,TYPE,SIZE,MODEL,ROTA,TRAN,RM,FSTYPE,MOUNTPOINT"])
        if lb.ok:
            try:
                tree = json.loads(lb.stdout).get("blockdevices", [])
            except json.JSONDecodeError:
                tree = []
            for d in tree:
                if d.get("type") != "disk" or str(d.get("name", "")).startswith(SKIP_DISK_PREFIX):
                    continue
                kind = "nvme" if str(d.get("name", "")).startswith("nvme") else (
                    "hdd" if str(d.get("rota")) in ("1", "True", "true") else "ssd")
                disks.append({
                    "name": d["name"], "model": (d.get("model") or "").strip() or None,
                    "size_bytes": int(d.get("size") or 0), "kind": kind,
                    "transport": d.get("tran"), "removable": str(d.get("rm")) in ("1", "True", "true"),
                    "partitions": [
                        {"name": c.get("name"), "fstype": c.get("fstype"), "mountpoint": c.get("mountpoint"),
                         "size_bytes": int(c.get("size") or 0)}
                        for c in d.get("children") or []
                    ],
                })
            out.add("disk_count", len(disks), unit="count", source="lsblk -J")
        else:
            out.missing("disk_count", source="lsblk", status=CollectStatus(lb.status.value),
                        quality=lb.stderr[:200] or None)
        out.data["disks"] = disks

        # 2) Espace libre par système de fichiers (lecture seule via statvfs)
        mounts_raw = ctx.read("/proc/self/mounts") or ctx.read("/proc/mounts") or ""
        mounts = parse_mounts(mounts_raw)
        fs_list = []
        for m in mounts:
            try:
                st = os.statvfs(ctx.path(m["mountpoint"]))
            except OSError:
                st = None
            if st is None:
                continue
            total = st.f_blocks * st.f_frsize
            free = st.f_bavail * st.f_frsize
            if total <= 0:
                continue
            pct = round(100 * free / total, 1)
            m.update(total_bytes=total, free_bytes=free, free_pct=pct)
            fs_list.append(m)
            out.add("fs_free_pct", pct, unit="%", source="statvfs", component=f"fs:{m['mountpoint']}")
            out.add("fs_free_bytes", free, unit="bytes", source="statvfs", component=f"fs:{m['mountpoint']}")
            out.add("fs_readonly", m["readonly"], unit="boolean", source="procfs:/proc/mounts",
                    component=f"fs:{m['mountpoint']}")
        out.data["filesystems"] = fs_list

        # 3) Santé SMART / NVMe
        for disk in disks:
            if ctx.is_cancelled():
                break
            dev = f"/dev/{disk['name']}"
            comp = f"disk:{disk['name']}"
            args = ["smartctl", "-j", "-H", "-A"]
            if ctx.profile != Profile.quick:
                args += ["-i", "-l", "selftest"]
            args.append(dev)
            # smartctl renvoie un masque de bits : on interprète nous-mêmes le code retour.
            res = run(args, accept_returncodes=tuple(range(256)), timeout=30)
            if res.status == RunStatus.unavailable:
                out.missing("smart_overall_passed", source="smartctl", component=comp,
                            status=CollectStatus.unavailable, quality="smartmontools non installé")
                continue
            if res.status != RunStatus.ok:
                out.missing("smart_overall_passed", source="smartctl", component=comp,
                            status=CollectStatus(res.status.value))
                continue
            rc = res.returncode or 0
            try:
                doc = json.loads(res.stdout or "{}")
            except json.JSONDecodeError:
                doc = {}
            msgs = " ".join(m.get("string", "") for m in (doc.get("smartctl") or {}).get("messages", []))
            if rc & 0b11:
                status = CollectStatus.permission_denied if "ermission" in msgs or "Operation not permitted" in msgs \
                    else CollectStatus.unavailable
                q = "droits root requis pour lire SMART" if status == CollectStatus.permission_denied else \
                    (msgs[:200] or "SMART non pris en charge par ce contrôleur ou pont USB")
                out.missing("smart_overall_passed", source="smartctl", component=comp, status=status, quality=q)
                continue
            parsed = parse_smartctl_json(doc)
            if not parsed:
                out.missing("smart_overall_passed", source="smartctl", component=comp,
                            status=CollectStatus.unavailable, quality="aucun indicateur SMART exploitable")
                continue
            disk["smart"] = parsed
            for k, v in parsed.items():
                out.add(k, v, unit=_UNITS.get(k, "boolean" if isinstance(v, bool) else "count"),
                        source="smartctl -j", component=comp)
            out.data.setdefault("smart_exit_bits", {})[disk["name"]] = rc
