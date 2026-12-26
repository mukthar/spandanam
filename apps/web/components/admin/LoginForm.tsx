"use client";

import { type FormEvent, useState } from "react";
import { useRouter } from "next/navigation";

import { Alert, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { AdminApiError, signIn } from "@/lib/admin-api";

function explain(error: unknown): string {
  const status = error instanceof AdminApiError ? error.status : null;
  // 422 means the API didn't accept the shape of the email address.
  if (status === 401 || status === 422) return "The email or password is incorrect.";
  if (status === 403) return "Signing in isn't allowed from this web address. Check ALLOWED_ORIGINS in the API's settings.";
  if (status === 429) return "Too many attempts. Wait 15 minutes, then try again.";
  return "Sign in isn't working right now. Try again in a moment.";
}

export function LoginForm() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [missing, setMissing] = useState({ email: false, password: false });
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const values = new FormData(form);
    const email = String(values.get("email")).trim();
    const password = String(values.get("password"));
    setError(null);
    setMissing({ email: !email, password: !password });
    if (!email || !password) {
      form.querySelector<HTMLInputElement>(email ? "#password" : "#email")?.focus();
      return;
    }
    setBusy(true);
    try {
      await signIn(email, password);
      router.replace("/admin");
    } catch (failure) {
      setError(explain(failure));
      setBusy(false);
    }
  }

  return (
    // method="post" keeps the password out of the address bar if the form is sent before the script loads.
    <form method="post" onSubmit={submit} noValidate className="space-y-4">
      {error && (
        <Alert variant="destructive">
          <AlertTitle className="line-clamp-none">{error}</AlertTitle>
        </Alert>
      )}
      <div className="space-y-2">
        <Label htmlFor="email">Email</Label>
        <Input id="email" name="email" type="email" autoComplete="username"
          aria-invalid={missing.email} aria-describedby={missing.email ? "email-problem" : undefined} />
        {missing.email && <p id="email-problem" className="text-sm text-destructive">Enter your email.</p>}
      </div>
      <div className="space-y-2">
        <Label htmlFor="password">Password</Label>
        <Input id="password" name="password" type="password" autoComplete="current-password"
          aria-invalid={missing.password} aria-describedby={missing.password ? "password-problem" : undefined} />
        {missing.password && <p id="password-problem" className="text-sm text-destructive">Enter your password.</p>}
      </div>
      <Button type="submit" className="w-full aria-disabled:opacity-50" aria-disabled={busy}>
        {busy ? "Signing in…" : "Sign in"}
      </Button>
    </form>
  );
}
