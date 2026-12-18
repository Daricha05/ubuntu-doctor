"""Collecteurs sur un faux /proc + /sys, et parseurs de sorties d'outils."""
from __future__ import annotations

import json

from app.collectors import storage as storage_mod
from app.collectors.base import CollectContext
from app.collectors.cpu import CpuCollector, parse_cpuinfo
from app.collectors.hardware import HardwareCollector, parse_lspci_mm
from app.collectors.logs import analyze_messages, classify
from app.collectors.memory import MemoryCollector, parse_psi
from app.collectors.network import parse_ping, parse_resolv
from app.collectors.power_gpu import PowerCollector
from app.collectors.security import SecurityCollector, parse_apt_simulation, parse_sshd_permit_root, parse_ss
from app.collectors.storage import parse_mounts, parse_smartctl_json
from app.collectors.system import parse_boot_time, parse_failed_units, parse_os_release
from app.collectors.thermal import ThermalCollector
from app.core.runner import RunResult, RunStatus
from app.schemas.common import CollectStatus
from app.schemas.diagnostics import Profile

from .conftest import FIXTURES


def ctx(root, profile=Profile.standard):
    return CollectContext(host_root=root, profile=profile)


def by_metric(out, metric, component=None):
    return [m for m in out.measurements if m.metric == metric and (component is None or m.component == component)]


def test_memory_collector(fake_root):
    out = MemoryCollector().run(ctx(fake_root))
    assert not out.errors
    assert by_metric(out, "mem_total_bytes")[0].value == 16000000 * 1024
    assert by_metric(out, "mem_available_pct")[0].value == 5.0
    assert by_metric(out, "swap_used_pct")[0].value == 95.0
    assert by_metric(out, "mem_psi_some_avg60")[0].value == 25.5
    assert all(m.source and m.collected_at for m in out.measurements)


def test_cpu_collector(fake_root):
    out = CpuCollector().run(ctx(fake_root, Profile.quick))
    assert by_metric(out, "cpu_threads")[0].value == 8
    assert by_metric(out, "cpu_cores")[0].value == 4
    assert by_metric(out, "cpu_load_ratio_15m")[0].value == 1.65
    assert by_metric(out, "cpu_throttle_events")[0].value == 42
    # cpufreq absent : statut explicite, pas de valeur inventée
    freq = by_metric(out, "cpu_freq_avg_mhz")[0]
    assert freq.status == CollectStatus.unavailable and freq.value is None


def test_thermal_collector(fake_root):
    out = ThermalCollector().run(ctx(fake_root))
    t = by_metric(out, "temperature", "cpu:coretemp/Package id 0")[0]
    assert t.value == 97.0 and t.unit == "degC"
    assert by_metric(out, "temperature_crit")[0].value == 100.0
    assert by_metric(out, "fan_rpm")[0].value == 4200
    assert by_metric(out, "sensor_count")[0].value == 1


def test_thermal_without_sensors_is_unavailable(tmp_path):
    out = ThermalCollector().run(ctx(tmp_path))
    sc = by_metric(out, "sensor_count")[0]
    assert sc.status == CollectStatus.unavailable


def test_power_collector(fake_root):
    out = PowerCollector().run(ctx(fake_root))
    assert by_metric(out, "battery_health_pct")[0].value == 38.6
    assert by_metric(out, "battery_cycles")[0].value == 812
    assert by_metric(out, "ac_online")[0].value is False


def test_hardware_dmi_and_placeholders(fake_root):
    out = HardwareCollector().run(ctx(fake_root))
    assert by_metric(out, "system_vendor")[0].value == "LENOVO"
    board = by_metric(out, "motherboard_model")[0]
    assert board.value is None and board.status == CollectStatus.unavailable  # « To be filled by O.E.M. »
    assert by_metric(out, "firmware_mode")[0].value == "bios/legacy"


def test_security_collector_reads_config(fake_root, monkeypatch):
    from app.collectors import security as sec

    monkeypatch.setattr(sec, "run", lambda args, **kw: RunResult(RunStatus.unavailable, command=" ".join(args)))
    out = SecurityCollector().run(ctx(fake_root))
    assert by_metric(out, "fw_ufw_enabled")[0].value is False
    assert by_metric(out, "unattended_upgrades_enabled")[0].value is False
    assert by_metric(out, "ssh_permit_root_login")[0].value == "yes"


def test_storage_collector_with_mocked_tools(tmp_path, monkeypatch):
    lsblk = {"blockdevices": [
        {"name": "nvme0n1", "type": "disk", "size": 512110190592, "model": "EXAMPLE NVMe", "rota": False, "tran": "nvme",
         "rm": False, "children": [{"name": "nvme0n1p2", "type": "part", "size": 500000000000, "fstype": "ext4",
                                    "mountpoint": "/"}]},
        {"name": "loop0", "type": "loop", "size": 1000},
    ]}
    smart = (FIXTURES / "smartctl_nvme_failing.json").read_text()

    def fake_run(args, **kw):
        if args[0] == "lsblk":
            return RunResult(RunStatus.ok, json.dumps(lsblk), "", 0, "lsblk")
        if args[0] == "smartctl":
            return RunResult(RunStatus.ok, smart, "", 8, "smartctl")
        return RunResult(RunStatus.unavailable)

    monkeypatch.setattr(storage_mod, "run", fake_run)
    out = storage_mod.StorageCollector().run(ctx(tmp_path))
    assert by_metric(out, "disk_count")[0].value == 1
    assert by_metric(out, "nvme_media_errors")[0].value == 17
    assert by_metric(out, "smart_overall_passed")[0].value is False
    assert out.data["disks"][0]["kind"] == "nvme"


def test_storage_smart_permission_denied(tmp_path, monkeypatch):
    lsblk = {"blockdevices": [{"name": "sda", "type": "disk", "size": 1, "rota": True}]}
    denied = json.dumps({"smartctl": {"messages": [{"string": "Smartctl open device: /dev/sda failed: Permission denied"}]}})

    def fake_run(args, **kw):
        if args[0] == "lsblk":
            return RunResult(RunStatus.ok, json.dumps(lsblk), "", 0)
        return RunResult(RunStatus.ok, denied, "", 2)

    monkeypatch.setattr(storage_mod, "run", fake_run)
    out = storage_mod.StorageCollector().run(ctx(tmp_path))
    m = by_metric(out, "smart_overall_passed")[0]
    assert m.status == CollectStatus.permission_denied and m.value is None


def test_parsers():
    assert parse_cpuinfo("processor : 0\nmodel name : X\n")["logical"] == 1
    assert parse_psi("some avg10=1.0 avg60=2.0 avg300=3.0 total=4")["some_avg60"] == 2.0
    nv = parse_smartctl_json(json.loads((FIXTURES / "smartctl_nvme_failing.json").read_text()))
    assert nv["nvme_critical_warning"] == 4 and nv["nvme_percentage_used"] == 93 and nv["disk_temperature"] == 71
    sata = parse_smartctl_json(json.loads((FIXTURES / "smartctl_sata_pending.json").read_text()))
    assert sata["smart_pending_sectors"] == 2 and sata["smart_reallocated_sectors"] == 8 and sata["last_selftest_passed"]
    assert parse_lspci_mm('00:02.0 "VGA compatible controller [0300]" "Intel Corporation [8086]" "UHD 620 [5917]"')[0]["vendor"].startswith("Intel")
    assert parse_ping("4 packets transmitted, 3 received, 25% packet loss, time 3004ms\nrtt min/avg/max/mdev = 10.1/12.5/15.0/1.1 ms") == {"loss_pct": 25.0, "rtt_avg_ms": 12.5}
    assert parse_resolv("nameserver 1.1.1.1\nnameserver 9.9.9.9\n") == ["1.1.1.1", "9.9.9.9"]
    ss = parse_ss("tcp LISTEN 0 4096 127.0.0.53%lo:53 0.0.0.0:*\ntcp LISTEN 0 128 0.0.0.0:22 0.0.0.0:*\ntcp LISTEN 0 128 [::]:22 [::]:*\n")
    assert {(s["port"], s["scope"]) for s in ss} == {("53", "loopback"), ("22", "all")}
    total, sec = parse_apt_simulation("Inst libc6 [2.39-0ubuntu8.3] (2.39-0ubuntu8.4 Ubuntu:24.04/noble-updates, Ubuntu:24.04/noble-security [amd64])\n"
                                      "Inst vim [1] (2 Ubuntu:24.04/noble-updates [amd64])\nConf libc6\n")
    assert (total, sec) == (2, 1)
    assert parse_sshd_permit_root("#PermitRootLogin yes\nPermitRootLogin no") == "no"
    assert parse_boot_time("Startup finished in 3.1s (kernel) + 1min 9.8s (userspace) = 1min 12.9s") == 72.9
    assert parse_boot_time("Startup finished in 2.0s (kernel) + 4.5s (userspace) = 6.5s") == 6.5
    assert parse_failed_units("● snapd.service loaded failed failed Snap Daemon\n")[0]["unit"] == "snapd.service"
    assert parse_os_release('ID=ubuntu\nVERSION_ID="24.04"')["VERSION_ID"] == "24.04"
    mounts = parse_mounts("/dev/sda2 / ext4 rw,relatime 0 0\ntmpfs /run tmpfs rw 0 0\n/dev/sda1 /boot/efi vfat ro 0 0\n")
    assert [m["mountpoint"] for m in mounts] == ["/", "/boot/efi"] and mounts[1]["readonly"]


def test_log_analysis_groups_and_classifies():
    msgs = [("kernel", f"blk_update_request: I/O error, dev sda, sector {i}") for i in range(7)]
    msgs += [("kernel", "Out of memory: Killed process 4242 (firefox)"),
             ("systemd", "Failed to start foo.service")]
    a = analyze_messages(msgs)
    assert a["total"] == 9
    assert a["by_pattern"]["storage_io_error"] == 7 and a["by_pattern"]["oom"] == 1
    assert a["groups"][0]["count"] == 7  # regroupement malgré des numéros de secteur différents
    assert classify("NVRM: Xid (PCI:0000:01:00): 79") == "gpu_error"
