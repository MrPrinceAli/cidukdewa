"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import type { Candidate } from "@/lib/types";
import { Card, CardContent } from "@/components/ui/card";
import { StatusBadge, CategoryBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Table, THead, TBody, TR, TH, TD } from "@/components/ui/table";
import { useLang } from "@/lib/i18n";

export default function ReviewPage() {
  const { t } = useLang();
  const L = (id: string, en: string) => t(id, en);
  const [items, setItems] = useState<Candidate[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .candidates({ status: "NEEDS_REVIEW" })
      .then((r) => setItems(r.candidates))
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="font-display text-3xl font-semibold tracking-tight">Review Workspace</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          {L(
            "Kandidat yang menunggu keputusan manusia. AI tidak pernah menyetujui atau submit otomatis.",
            "Candidates waiting for a human decision. AI never approves or submits on its own.",
          )}
        </p>
      </div>
      <Card>
        <CardContent className="p-0">
          {error && <p className="p-4 text-xs text-danger">{error}</p>}
          {loading ? (
            <p className="p-4 text-xs text-muted-foreground">{L("Memuat...", "Loading...")}</p>
          ) : items.length === 0 ? (
            <p className="p-4 text-xs text-muted-foreground">
              {L("Tidak ada kandidat menunggu review. Jalankan inspeksi/AI terlebih dahulu.", "No candidates waiting for review. Run inspection or AI first.")}
            </p>
          ) : (
            <Table>
              <THead><TR><TH>URL</TH><TH>{L("Kategori", "Category")}</TH><TH>{L("Status", "Status")}</TH><TH>{L("Terlihat", "Last seen")}</TH><TH>{L("Aksi", "Action")}</TH></TR></THead>
              <TBody>
                {items.map((c) => (
                  <TR key={c.id}>
                    <TD className="max-w-[380px] truncate-1">
                      <Link href={`/candidates/${c.id}`} className="text-accent hover:underline">{c.original_url}</Link>
                    </TD>
                    <TD><CategoryBadge category={c.category} /></TD>
                    <TD><StatusBadge status={c.lifecycle_status} /></TD>
                    <TD className="text-xs text-muted-foreground">{c.last_seen_at?.slice(0, 19)}</TD>
                    <TD><Link href={`/candidates/${c.id}`}><Button size="sm" variant="primary">{L("Buka Review", "Open Review")}</Button></Link></TD>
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
