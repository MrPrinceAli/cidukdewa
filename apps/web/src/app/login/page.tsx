"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Field } from "@/components/ui/label";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("analyst@cidukdewa.local");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await api.login(email, password);
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Gagal masuk");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="grid min-h-screen place-items-center p-5">
      <Card className="w-full max-w-sm">
        <CardContent className="pt-6">
          <div className="mb-6 text-center">
            <div className="mx-auto mb-3 grid h-12 w-12 place-items-center rounded-xl bg-gradient-to-br from-accent to-[hsl(190_90%_30%)] text-lg font-extrabold text-[hsl(190_90%_6%)]">
              CD
            </div>
            <h1 className="text-xl font-bold">CidukDewa</h1>
            <p className="text-xs text-muted-foreground">OSINT &amp; Cyber Threat Intelligence Platform</p>
          </div>
          {error && (
            <div className="mb-4 rounded-md border border-[hsl(0_90%_71%/0.35)] bg-[hsl(0_90%_71%/0.1)] px-3 py-2 text-xs text-[hsl(0_90%_78%)]">
              {error}
            </div>
          )}
          <form onSubmit={onSubmit}>
            <Field label="Email" htmlFor="email">
              <Input
                id="email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                autoFocus
              />
            </Field>
            <Field label="Password" htmlFor="password">
              <Input
                id="password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </Field>
            <Button variant="primary" className="w-full" disabled={loading}>
              {loading ? "Memproses..." : "Masuk"}
            </Button>
          </form>
          <p className="mt-4 text-[11px] leading-relaxed text-muted-foreground">
            Mode lokal single-user. Kredensial default dapat diubah lewat <code>.env</code> backend
            (<code>DEV_USER_EMAIL</code> / <code>DEV_USER_PASSWORD</code>).
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
