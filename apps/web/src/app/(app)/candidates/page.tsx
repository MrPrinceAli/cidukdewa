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
        <h1 className="text-xl font-bold">Candidate Explorer</h1>
        <p className="text-xs text-muted-foreground">
          Cari dan filter kandidat berdasarkan kategori, status siklus hidup, dan sumber.
        </p>
      </div>

      <Card>
        <CardContent className="grid gap-3 pt-4 sm:grid-cols-[1fr_180px_200px_auto_auto] sm:items-end">
          <div>
            <label className="mb-1 block text-xs font-semibold text-muted-foreground">Cari URL / host</label>
            <Input placeholder="contoh: tokobudi" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-muted-foreground">Status</label>
            <Select value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">Semua</option>
              {LIFECYCLE.map((s) => <option key={s} value={s}>{s}</option>)}
            </Select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-muted-foreground">Kategori</label>
            <Select value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="">Semua</option>
              {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
            </Select>
          </div>
          <Button variant="default" onClick={() => { setQ(""); setStatus(""); setCategory(""); }}>Reset</Button>
        </CardContent>
      </Card>

      <Card>
        <CardContent className="p-0">
          {error && <p className="p-4 text-xs text-[hsl(0_90%_78%)]">{error}</p>}
          {loading ? (
            <p className="p-4 text-xs text-muted-foreground">Memuat...</p>
          ) : items.length === 0 ? (
            <p className="p-4 text-xs text-muted-foreground">
              Tidak ada kandidat yang cocok. <Link href="/discovery" className="text-accent">Tambah kandidat</Link>.
            </p>
          ) : (
            <Table>
              <THead>
                <TR><TH>URL</TH><TH>Host</TH><TH>Kategori</TH><TH>Status</TH><TH>Review</TH><TH>Organizer</TH><TH>Terlihat</TH></TR>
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
