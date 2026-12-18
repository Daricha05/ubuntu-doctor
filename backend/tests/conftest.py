from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import Settings, set_settings  # noqa: E402
from app.database import db as dbmod  # noqa: E402
from app.diagnostics import pipeline  # noqa: E402

TOKEN = "test-token-0123456789abcdef"
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    monkeypatch.delenv("UDA_CLOUD_API_KEY", raising=False)
    s = Settings(data_dir=tmp_path / "data", session_token=TOKEN, helper_path=tmp_path / "no-helper")
    s.ensure_dirs()
    set_settings(s)
    dbmod.reset_db(None)
    pipeline.reset_manager(None)
    # pas de trousseau système pendant les tests
    monkeypatch.setitem(sys.modules, "keyring", None)
    yield s
    dbmod.reset_db(None)
    pipeline.reset_manager(None)


@pytest.fixture
def db(isolated_settings):
    return dbmod.get_db()


@pytest.fixture
def fake_root(tmp_path):
    """Faux /proc et /sys reproduisant un portable Intel avec NVMe."""
    root = tmp_path / "root"

    def w(rel: str, content: str) -> None:
        p = root / rel.lstrip("/")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)

    w("/proc/meminfo", "MemTotal:       16000000 kB\nMemFree:  500000 kB\nMemAvailable:    800000 kB\n"
                       "Buffers: 10000 kB\nCached: 200000 kB\nSwapTotal: 2000000 kB\nSwapFree: 100000 kB\n")
    w("/proc/pressure/memory", "some avg10=30.00 avg60=25.50 avg300=10.00 total=1\nfull avg10=1.00 avg60=0.50 avg300=0.20 total=1\n")
    w("/proc/cpuinfo", "".join(
        f"processor\t: {i}\nmodel name\t: Intel(R) Core(TM) i7-8550U CPU @ 1.80GHz\nphysical id\t: 0\ncore id\t\t: {i // 2}\n"
        f"flags\t\t: fpu vmx sse\n\n" for i in range(8)))
    w("/proc/loadavg", "9.10 8.50 13.20 2/300 1234\n")
    w("/proc/stat", "cpu  100 0 100 800 0 0 0 0 0 0\n")
    w("/proc/uptime", "3600.5 100.0\n")
    w("/sys/class/hwmon/hwmon0/name", "coretemp\n")
    w("/sys/class/hwmon/hwmon0/temp1_input", "97000\n")
    w("/sys/class/hwmon/hwmon0/temp1_label", "Package id 0\n")
    w("/sys/class/hwmon/hwmon0/temp1_crit", "100000\n")
    w("/sys/class/hwmon/hwmon0/temp1_max", "100000\n")
    w("/sys/class/hwmon/hwmon1/name", "thinkpad\n")
    w("/sys/class/hwmon/hwmon1/fan1_input", "4200\n")
    w("/sys/devices/system/cpu/cpu0/thermal_throttle/core_throttle_count", "12\n")
    w("/sys/devices/system/cpu/cpu0/thermal_throttle/package_throttle_count", "30\n")
    w("/sys/class/power_supply/BAT0/type", "Battery\n")
    w("/sys/class/power_supply/BAT0/energy_full", "22000000\n")
    w("/sys/class/power_supply/BAT0/energy_full_design", "57000000\n")
    w("/sys/class/power_supply/BAT0/capacity", "80\n")
    w("/sys/class/power_supply/BAT0/cycle_count", "812\n")
    w("/sys/class/power_supply/BAT0/status", "Discharging\n")
    w("/sys/class/power_supply/AC/type", "Mains\n")
    w("/sys/class/power_supply/AC/online", "0\n")
    w("/sys/class/dmi/id/sys_vendor", "LENOVO\n")
    w("/sys/class/dmi/id/product_name", "20KH006M\n")
    w("/sys/class/dmi/id/bios_version", "N23ET75W (1.50 )\n")
    w("/sys/class/dmi/id/board_name", "To be filled by O.E.M.\n")
    w("/etc/os-release", 'PRETTY_NAME="Ubuntu 24.04.1 LTS"\nNAME="Ubuntu"\nVERSION_ID="24.04"\nVERSION="24.04.1 LTS (Noble Numbat)"\nID=ubuntu\n')
    w("/etc/ufw/ufw.conf", "ENABLED=no\nLOGLEVEL=low\n")
    w("/etc/apt/apt.conf.d/20auto-upgrades", 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "0";\n')
    w("/etc/ssh/sshd_config", "# comment\nPermitRootLogin yes\n")
    w("/etc/resolv.conf", "nameserver 127.0.0.53\noptions edns0\n")
    return root
