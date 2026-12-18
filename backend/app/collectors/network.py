"""Réseau : interfaces, routes, DNS, connectivité (MOD-012)."""
from __future__ import annotations

import json
import re

from ..core.runner import run
from ..schemas.common import CollectStatus, Module
from ..schemas.diagnostics import Profile
from .base import CollectContext, Collector, CollectorOutput

_TARGET = re.compile(r"^[A-Za-z0-9.\-:]{1,253}$")


def parse_ping(text: str) -> dict:
    res: dict = {}
    m = re.search(r"(\d+(?:\.\d+)?)% packet loss", text)
    if m:
        res["loss_pct"] = float(m.group(1))
    m = re.search(r"= [\d.]+/([\d.]+)/[\d.]+", text)
    if m:
        res["rtt_avg_ms"] = float(m.group(1))
    return res


def parse_resolv(text: str) -> list[str]:
    return [ln.split()[1] for ln in text.splitlines() if ln.strip().startswith("nameserver") and len(ln.split()) > 1]


class NetworkCollector(Collector):
    id = "network.core"
    module = Module.network

    def collect(self, ctx: CollectContext, out: CollectorOutput) -> None:
        ifaces = []
        r = run(["ip", "-j", "addr"])
        if r.ok:
            for i in json.loads(r.stdout or "[]"):
                if i.get("ifname") == "lo":
                    continue
                addrs = [a.get("family") for a in i.get("addr_info", [])]
                ifaces.append({"name": i.get("ifname"), "state": i.get("operstate"),
                               "ipv4": "inet" in addrs, "ipv6": "inet6" in addrs,
                               "kind": (i.get("link_type") or "")})
            up = [i for i in ifaces if i["state"] in ("UP", "UNKNOWN") and (i["ipv4"] or i["ipv6"])]
            out.add("net_interfaces_up", len(up), unit="count", source="ip -j addr")
        else:
            # repli sysfs
            import glob
            import os

            for p in glob.glob(str(ctx.path("/sys/class/net/*"))):
                name = os.path.basename(p)
                if name == "lo":
                    continue
                state = (ctx.read(f"/sys/class/net/{name}/operstate") or "unknown").upper()
                ifaces.append({"name": name, "state": state, "ipv4": None, "ipv6": None, "kind": ""})
            out.add("net_interfaces_up", sum(1 for i in ifaces if i["state"] == "UP"), unit="count",
                    source="sysfs:/sys/class/net", quality="adresses non vérifiées (iproute2 indisponible)")
        out.data["interfaces"] = ifaces

        rt = run(["ip", "-j", "route", "show", "default"])
        if rt.ok:
            routes = json.loads(rt.stdout or "[]")
            out.add("net_default_route", bool(routes), unit="boolean", source="ip -j route")
            out.data["default_routes"] = [{"dev": x.get("dev"), "via": "<passerelle>" if x.get("gateway") else None}
                                          for x in routes]
        else:
            out.missing("net_default_route", source="ip route", status=CollectStatus(rt.status.value))

        dns = parse_resolv(ctx.read("/etc/resolv.conf") or "")
        out.add("net_dns_servers", len(dns), unit="count", source="file:/etc/resolv.conf",
                quality="127.0.0.53 = résolveur local systemd-resolved" if "127.0.0.53" in dns else None)

        # Tests de connectivité : uniquement hors profil rapide, cibles validées.
        if ctx.profile == Profile.quick:
            return
        count = "10" if ctx.profile == Profile.deep else "4"
        for target in ctx.network_targets[:5]:
            if ctx.is_cancelled():
                break
            if not _TARGET.match(target) or target.startswith("-"):
                continue
            p = run(["ping", "-n", "-q", "-c", count, "-W", "2", target], timeout=30, accept_returncodes=(0, 1))
            comp = f"target:{target}"
            if not p.ok:
                out.missing("net_ping_loss_pct", source="ping", component=comp, status=CollectStatus(p.status.value),
                            quality=(p.stderr or "")[:150] or None)
                continue
            res = parse_ping(p.stdout)
            if "loss_pct" in res:
                out.add("net_ping_loss_pct", res["loss_pct"], unit="%", source=f"ping -c {count}", component=comp)
            if "rtt_avg_ms" in res:
                out.add("net_ping_rtt_ms", res["rtt_avg_ms"], unit="ms", source=f"ping -c {count}", component=comp)
