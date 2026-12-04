"""Group domains into operator clusters from shared fingerprints.

Two domains are linked when they share
  * one highly specific value (tracker ID, certificate, APK/package, declared
    redirect, customer-service contact), or
  * values from at least two different signal classes (e.g. favicon + name
    pattern, favicon + IP).
A weak signal (IP) never links on its own, and very common values (shared by
more than MAX_SHARED domains, e.g. a template's stock favicon) are ignored. This
follows the contest's independence rule: a cluster must rest on >=2 classes.
"""
from __future__ import annotations

import hashlib
import sqlite3
from collections import defaultdict
from itertools import combinations

from .fingerprints import HANDBOOK_CLASSES, STRONG_LINK_CLASSES

MAX_SHARED = 200
# Members that count as "verified" gambling domains of the operator.
VERIFIED = {"VALID", "BLOCKED_ID"}
LINK_KINDS = {"declares", "redirect_to"}  # value is the other domain itself


class _UF:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def _members(conn: sqlite3.Connection, workspace_id: str) -> dict[str, dict]:
    """Best candidate per registrable domain (VALID first, then score, then newest)."""
    rank = {"VALID": 0, "BLOCKED_ID": 1, "NOT_JUDOL": 3, "PARKED": 4, "DEAD": 4, "UNKNOWN": 2, "HUB": 5}
    out: dict[str, dict] = {}
    for row in conn.execute(
        "SELECT id, hostname, registrable_domain, original_url, validity, validity_reason, signal_score,"
        " trustpositif_status, lifecycle_status, first_seen_at, updated_at FROM candidates WHERE workspace_id = ?",
        (workspace_id,),
    ).fetchall():
        r = dict(row)
        domain = r["registrable_domain"] or r["hostname"]
        key = (rank.get(r["validity"] or "UNKNOWN", 2), -(r["signal_score"] or 0), r["updated_at"] or "")
        best = out.get(domain)
        if best is None or key < best["_key"]:
            out[domain] = {**r, "domain": domain, "_key": key}
    return out


def _excluded(domain: str) -> bool:
    """Link hubs / shorteners are shared platforms: never cluster members."""
    from .discovery_engine import PATH_HOSTS

    return domain in PATH_HOSTS


def build(conn: sqlite3.Connection, workspace_id: str) -> list[dict]:
    members = {d: m for d, m in _members(conn, workspace_id).items() if not _excluded(d)}
    by_value: dict[tuple[str, str], dict] = {}
    for row in conn.execute(
        "SELECT domain, kind, value, signal_class, weak FROM fingerprints WHERE workspace_id = ?", (workspace_id,)
    ).fetchall():
        if _excluded(row["domain"]) or (row["kind"] in LINK_KINDS and _excluded(row["value"])):
            continue
        key = (row["kind"], row["value"])
        entry = by_value.setdefault(key, {"class": row["signal_class"], "weak": bool(row["weak"]), "domains": set()})
        entry["domains"].add(row["domain"])

    pair_classes: dict[tuple[str, str], set[str]] = defaultdict(set)
    pair_signals: dict[tuple[str, str], list[tuple[str, str, str]]] = defaultdict(list)
    for (kind, value), entry in by_value.items():
        if kind in LINK_KINDS:
            for domain in entry["domains"]:
                if value in members and value != domain:
                    pair = tuple(sorted((domain, value)))
                    pair_classes[pair].add(entry["class"])
                    pair_signals[pair].append((entry["class"], kind, value))
            continue
        domains = sorted(entry["domains"])
        if len(domains) < 2 or len(domains) > MAX_SHARED:
            continue
        for a, b in combinations(domains, 2):
            pair_classes[(a, b)].add(entry["class"])
            pair_signals[(a, b)].append((entry["class"], kind, value))

    uf = _UF()
    edges: list[tuple[str, str]] = []
    for pair, classes in pair_classes.items():
        strong = classes & STRONG_LINK_CLASSES
        if strong or len(classes) >= 2 and classes - {"infra"}:
            uf.union(*pair)
            edges.append(pair)

    groups: dict[str, set[str]] = defaultdict(set)
    for domain in members:
        groups[uf.find(domain)].add(domain)
    for a, b in edges:
        groups[uf.find(a)].update({a, b})

    clusters = []
    for root, domains in groups.items():
        domains = {d for d in domains if d in members}
        if not domains:
            continue
        signals: dict[tuple[str, str], dict] = {}
        for pair in edges:
            if pair[0] in domains:
                for cls, kind, value in pair_signals[pair]:
                    s = signals.setdefault((kind, value), {"class": cls, "kind": kind, "value": value, "domains": set()})
                    s["domains"].update(pair)
        classes = {s["class"] for s in signals.values()}
        handbook = classes & HANDBOOK_CLASSES
        verified = sorted(d for d in domains if members[d]["validity"] in VERIFIED)
        rows = sorted(
            (members[d] for d in domains),
            key=lambda m: (m["_key"], m["domain"]),
        )
        clusters.append({
            "id": "CL-" + hashlib.sha1(min(domains).encode()).hexdigest()[:8],
            "domains": [{k: v for k, v in m.items() if k != "_key"} for m in rows],
            "size": len(domains),
            "verified": verified,
            "signals": [
                {**s, "domains": sorted(s["domains"])} for s in sorted(signals.values(), key=lambda s: (s["class"], s["kind"]))
            ],
            "classes": sorted(classes),
            "handbook_classes": sorted(handbook),
            "independent_classes": len(handbook) if handbook - {"infra"} else 0,
        })
    clusters.sort(key=lambda c: (-len(c["verified"]), -c["independent_classes"], -c["size"]))
    return clusters


def cluster_of(conn: sqlite3.Connection, workspace_id: str, domain: str) -> dict | None:
    for cluster in build(conn, workspace_id):
        if any(m["domain"] == domain for m in cluster["domains"]):
            return cluster
    return None


def cluster_items(cluster: dict) -> list[str]:
    """Cluster item codes the evidence supports (contest Appendix A.2)."""
    items: list[str] = []
    indep = cluster["independent_classes"]
    if indep >= 1:
        items.append("KLASTER_SIG1")
    if indep >= 2:
        items.append("KLASTER_SIG2")
    if indep >= 2 and len(cluster["verified"]) >= 3:
        items.append("KLASTER_3")
    if len(cluster["verified"]) >= 10 and indep >= 2:
        items.append("KLASTER_10")
    return items
