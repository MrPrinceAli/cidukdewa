"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import type { Candidate } from "@/lib/types";
import { Card, CardContent } from "@/components/ui/card";
import { StatusBadge, CategoryBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Table, THead, TBody, TR, TH, TD } from "@/components/ui/table";

export default function ReviewPage() {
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
        <h1 className="text-xl font-bold">Review Workspace</h1>
        <p className="text-xs text-muted-foreground">
          Kandidat yang menunggu keputusan manusia. AI tidak pernah menyetujui atau submit otomatis.
        </p>
      </div>
      <Card>
        <CardContent className="p-0">
          {error && <p className="p-4 text-xs text-[hsl(0_90%_78%)]">{error}</p>}
          {loading ? (
            <p className="p-4 text-xs text-muted-foreground">Memuat...</p>
          ) : items.length === 0 ? (
            <p className="p-4 text-xs text-muted-foreground">
              Tidak ada kandidat menunggu review. Jalankan inspeksi/AI terlebih dahulu.
            </p>
          ) : (
            <Table>
              <THead><TR><TH>URL</TH><TH>Kategori</TH><TH>Status</TH><TH>Terlihat</TH><TH>Aksi</TH></TR></THead>
              <TBody>
                {items.map((c) => (
                  <TR key={c.id}>
                    <TD className="max-w-[380px] truncate-1">
                      <Link href={`/candidates/${c.id}`} className="text-accent hover:underline">{c.original_url}</Link>
                    </TD>
                    <TD><CategoryBadge category={c.category} /></TD>
                    <TD><StatusBadge status={c.lifecycle_status} /></TD>
                    <TD className="text-xs text-muted-foreground">{c.last_seen_at?.slice(0, 19)}</TD>
                    <TD><Link href={`/candidates/${c.id}`}><Button size="sm" variant="primary">Buka Review</Button></Link></TD>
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
