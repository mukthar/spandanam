import { LoginForm } from "@/components/admin/LoginForm";
import { Brand } from "@/components/SiteHeader";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function AdminLogin() {
  return (
    <main className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center gap-6 px-4 py-10">
      <Brand />
      <Card>
        <CardHeader>
          <CardTitle>
            <h1>Admin sign in</h1>
          </CardTitle>
          <CardDescription>For the people who run SPANDANAM.</CardDescription>
        </CardHeader>
        <CardContent>
          <LoginForm />
        </CardContent>
      </Card>
    </main>
  );
}
