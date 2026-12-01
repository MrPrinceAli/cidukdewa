"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import type { Candidate } from "@/lib/types";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { StatusBadge, CategoryBadge, OrganizerBadge } from "@/components/ui/badge";
import { Table, THead, TBody, TR, TH, TD } from "@/components/ui/table";
import { useLang } from "@/lib/i18n";

const LIFECYCLE = [
  "DISCOVERED", "QUEUED_FOR_INSPECTION", "INSPECTED", "AI_ANALYZED", "NEEDS_REVIEW",
  "HUMAN_APPROVED", "READY_TO_SUBMIT", "SUBMITTED", "REJECTED_BY_REVIEW", "BENIGN",
  "INSUFFICIENT_EVIDENCE", "UNREACHABLE", "UNSAFE_TO_INSPECT", "INVALID_CONTEST_URL",
  "INTERNAL_DUPLICATE", "ARCHIVED",
];
const CATEGORIES = [
  "ONLINE_GAMBLING", "ILLEGAL_FINANCIAL_SERVICE_SUSPECTED", "PHISHING", "DIGITAL_SCAM",
  "OTHER_SUSPICIOUS_ACTIVITY", "BENIGN", "UNKNOWN",
];

export default function CandidatesPage() {
  const { t } = useLang();
  const L = (id: string, en: string) => t(id, en);
  const [items, setItems] = useState<Candidate[]>([]);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [category, setCategory] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    api
      .candidates({ q, status, category })
      .then((r) => setItems(r.candidates))
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [q, status, category]);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="font-display text-3xl font-semibold tracking-tight">Candidate Explorer</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          {L(
            "Cari dan filter kandidat berdasarkan kategori, status siklus hidup, dan sumber.",
            "Search and filter candidates by category, lifecycle status, and source.",
          )}
        </p>
      </div>

      <Card>
        <CardContent className="grid gap-3 pt-4 sm:grid-cols-[1fr_180px_200px_auto_auto] sm:items-end">
          <div>
            <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-muted-foreground">{L("Cari URL / host", "Search URL / host")}</label>
            <Input placeholder={L("contoh: tokobudi", "e.g. tokobudi")} value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <div>
            <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-muted-foreground">{L("Status", "Status")}</label>
            <Select value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">{L("Semua", "All")}</option>
              {LIFECYCLE.map((s) => <option key={s} value={s}>{s}</option>)}
            </Select>
          </div>
          <div>
            <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-muted-foreground">{L("Kategori", "Category")}</label>
            <Select value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="">{L("Semua", "All")}</option>
              {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
            </Select>
          </div>
          <Button variant="default" onClick={() => { setQ(""); setStatus(""); setCategory(""); }}>{L("Reset", "Reset")}</Button>
        </CardContent>
      </Card>

      <Card>
        <CardContent className="p-0">
          {error && <p className="p-4 text-xs text-danger">{error}</p>}
          {loading ? (
            <p className="p-4 text-xs text-muted-foreground">{L("Memuat...", "Loading...")}</p>
          ) : items.length === 0 ? (
            <p className="p-4 text-xs text-muted-foreground">
              {L("Tidak ada kandidat yang cocok. ", "No matching candidates. ")}
              <Link href="/discovery" className="text-accent">{L("Tambah kandidat", "Add a candidate")}</Link>.
            </p>
          ) : (
            <Table>
              <THead>
                <TR>
                  <TH>URL</TH><TH>Host</TH><TH>{L("Kategori", "Category")}</TH><TH>{L("Status", "Status")}</TH><TH>Review</TH><TH>Organizer</TH><TH>{L("Terlihat", "Last seen")}</TH>
                </TR>
              </THead>
              <TBody>
                {items.map((c) => (
                  <TR key={c.id}>
                    <TD className="max-w-[320px] truncate-1">
                      <Link href={`/candidates/${c.id}`} className="text-accent hover:underline">{c.original_url}</Link>
                    </TD>
                    <TD className="font-mono text-xs text-muted-foreground">{c.hostname}</TD>
                    <TD><CategoryBadge category={c.category} /></TD>
                    <TD><StatusBadge status={c.lifecycle_status} /></TD>
                    <TD className="text-xs">{c.review_decision ?? "-"}</TD>
                    <TD>{c.organizer_status ? <OrganizerBadge status={c.organizer_status} /> : "-"}</TD>
                    <TD className="text-xs text-muted-foreground">{c.last_seen_at?.slice(0, 19)}</TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
