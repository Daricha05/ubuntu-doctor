"""Moteur de règles, corrélation et score."""
from __future__ import annotations

from app.collectors.base import CollectContext
from app.collectors.cpu import CpuCollector
from app.collectors.memory import MemoryCollector
from app.collectors.power_gpu import PowerCollector
from app.collectors.security import SecurityCollector
from app.collectors.thermal import ThermalCollector
from app.core.runner import RunResult, RunStatus
from app.diagnostics.engine import MeasurementIndex, default_ruleset, evaluate, RULES
from app.diagnostics.scoring import compute_score
from app.schemas.common import CollectStatus, Measurement
from app.schemas.diagnostics import Profile
from app.schemas.findings import Confidence, Severity


def m(metric, value, component=None, collector="storage.core", unit=None, status=CollectStatus.ok, quality=None):
    return Measurement(collector_id=collector, component=component or collector.split(".")[0], metric=metric,
                       value=value, unit=unit, source="test", status=status, quality=quality)


def by_rule(findings, rule_id):
    return [f for f in findings if f.rule_id == rule_id]


def test_every_ruleset_rule_is_implemented_and_vice_versa():
    from app.diagnostics import rules  # noqa: F401

    assert set(RULES) == set(default_ruleset().rules)


def test_smart_media_errors_confirmed_and_evidenced():
    res = evaluate([m("nvme_media_errors", 3, "disk:nvme0n1", unit="count"),
                    m("smart_overall_passed", True, "disk:nvme0n1")])
    f = by_rule(res.findings, "storage.smart_media_errors")[0]
    assert f.severity == Severity.high and f.confidence == Confidence.confirmed
    assert f.evidence[0].metric == "nvme_media_errors" and f.evidence[0].observed_value == 3
    assert f.recommendations[0].action_type == "backup_data"
    assert not res.rule_errors


def test_healthy_values_produce_no_findings():
    res = evaluate([m("nvme_media_errors", 0, "disk:nvme0n1"), m("smart_overall_passed", True, "disk:nvme0n1"),
                    m("nvme_percentage_used", 3, "disk:nvme0n1"), m("nvme_critical_warning", 0, "disk:nvme0n1"),
                    m("mem_available_pct", 60.0, collector="memory.core"), m("cpu_load_ratio_15m", 0.2, collector="cpu.core")])
    assert res.findings == []


def test_correlation_raises_confidence_of_log_io_errors():
    base = [m("log_pattern_count", 9, "log:storage_io_error", collector="logs.journal")]
    alone = by_rule(evaluate(base).findings, "storage.io_errors_in_logs")[0]
    assert alone.confidence == Confidence.medium
    both = evaluate(base + [m("smart_pending_sectors", 4, "disk:sda")]).findings
    f = by_rule(both, "storage.io_errors_in_logs")[0]
    assert f.confidence == Confidence.high
    assert any("sector_issues" in c for c in f.correlated_with)
    assert any("sans en apporter la preuve" in lim for lim in f.limitations)


def test_not_testable_is_never_reported_as_healthy():
    res = evaluate([m("smart_overall_passed", None, "disk:sda", status=CollectStatus.permission_denied,
                      quality="droits root requis"),
                    m("sensor_count", 0, collector="thermal.hwmon", status=CollectStatus.unavailable)])
    s = by_rule(res.findings, "storage.smart_not_testable")[0]
    t = by_rule(res.findings, "thermal.no_sensors")[0]
    assert s.confidence == t.confidence == Confidence.not_testable
    assert any("ne signifie pas" in lim for lim in s.limitations)


def test_fake_laptop_end_to_end(fake_root, monkeypatch):
    from app.collectors import security as sec

    monkeypatch.setattr(sec, "run", lambda args, **kw: RunResult(RunStatus.unavailable))
    c = CollectContext(host_root=fake_root, profile=Profile.standard)
    ms, data = [], {}
    for col in (CpuCollector(), MemoryCollector(), ThermalCollector(), PowerCollector(), SecurityCollector()):
        out = col.run(c)
        ms += out.measurements
        data[col.module.value] = out.data
    ms.append(m("log_pattern_count", 3, "log:thermal", collector="logs.journal"))
    res = evaluate(ms, data)
    ids = {f.rule_id for f in res.findings}
    assert {"cpu.high_temperature", "cpu.thermal_throttling", "cpu.sustained_load", "memory.low_available",
            "memory.pressure", "memory.swap_heavy", "power.battery_worn", "security.firewall_inactive",
            "security.ssh_root_login", "security.no_auto_updates"} <= ids
    thr = by_rule(res.findings, "cpu.thermal_throttling")[0]
    # compteur + journaux = medium/high, relevé à confirmed par la corrélation avec la température
    assert thr.severity == Severity.medium and thr.confidence == Confidence.confirmed
    assert by_rule(res.findings, "power.battery_worn")[0].severity == Severity.high  # 38.6 % < 40 %
    # tri : gravité décroissante
    order = [f.severity for f in res.findings]
    rank = {Severity.critical: 0, Severity.high: 1, Severity.medium: 2, Severity.low: 3, Severity.info: 4}
    assert order == sorted(order, key=rank.get)


def test_low_free_space_on_root_proposes_whitelisted_cleanup():
    res = evaluate([m("fs_free_pct", 2.0, "fs:/"), m("fs_free_bytes", 10, "fs:/")],
                   {"storage": {"filesystems": [{"mountpoint": "/", "total_bytes": 100 * 2**30}]}})
    f = by_rule(res.findings, "storage.low_free_space")[0]
    assert f.severity == Severity.high
    from app.repair.catalog import CATALOG

    repairs = [r.repair_action_id for r in f.recommendations if r.repair_action_id]
    assert repairs and all(r in CATALOG for r in repairs)


def test_small_annex_volume_is_ignored():
    res = evaluate([m("fs_free_pct", 2.0, "fs:/opt/tool")],
                   {"storage": {"filesystems": [{"mountpoint": "/opt/tool", "total_bytes": 50 * 2**20}]}})
    assert not by_rule(res.findings, "storage.low_free_space")


def test_score_excludes_unevaluated_domains_and_reflects_findings():
    rs = default_ruleset()
    ms = [m("mem_available_pct", 60.0, collector="memory.core"), m("disk_count", 1)]
    idx = MeasurementIndex(ms)
    clean = compute_score([], idx, rs)
    assert clean.value == 100.0
    assert "gpu" in clean.not_evaluated and "security" in clean.not_evaluated
    assert 0 < clean.coverage < 1
    res = evaluate(ms + [m("smart_overall_passed", False, "disk:sda")])
    bad = compute_score(res.findings, MeasurementIndex(ms), rs)
    assert bad.value < clean.value
    storage = next(d for d in bad.domains if d.domain == "storage")
    assert storage.penalty == 60.0  # critique confirmé
    assert bad.formula_version == rs.score_formula_version


def test_failing_rule_is_isolated(monkeypatch):
    def boom(ctx):
        raise RuntimeError("bug")

    monkeypatch.setitem(RULES, "storage.nvme_wear", boom)
    res = evaluate([m("nvme_media_errors", 1, "disk:nvme0n1")])
    assert "storage.nvme_wear" in res.rule_errors
    assert by_rule(res.findings, "storage.smart_media_errors")
