"use client";

import { type ReactNode, useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import type { Dashboard, IngestionLog, IngestionRun, SourceStatus } from "@spandanam/shared-types/admin";

import { RefreshControl } from "@/components/admin/RefreshControl";
import { RunBadge } from "@/components/admin/RunBadge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { AdminApiError, getDashboard, getRecentErrors, getRecentRuns, getSources } from "@/lib/admin-api";
import { formatAdminTime } from "@/lib/format";

interface Data {
  dashboard: Dashboard;
  sources: SourceStatus[];
  runs: IngestionRun[];
  errors: IngestionLog[];
}
type Part = keyof Data;

const LOADERS: { [P in Part]: () => Promise<Data[P]> } = {
  dashboard: getDashboard,
  sources: getSources,
  runs: getRecentRuns,
  errors: getRecentErrors,
};
const PARTS = Object.keys(LOADERS) as Part[];

export function AdminDashboard() {
  const router = useRouter();
  const [data, setData] = useState<Partial<Data>>({});
  const [failed, setFailed] = useState<Part[]>([]);
  const signedOut = useCallback(() => router.replace("/admin/login"), [router]);

  /** Each part loads by itself, so one failure leaves the rest of the page useful. */
  const load = useCallback(async () => {
    const results = await Promise.allSettled(PARTS.map((part) => LOADERS[part]()));
    const problems = results.map((r) => (r.status === "rejected" ? r.reason : null));
    if (problems.some((p) => p instanceof AdminApiError && p.status === 401)) return signedOut();
    setData((old) => ({
      ...old,
      ...Object.fromEntries(results.flatMap((r, i) => (r.status === "fulfilled" ? [[PARTS[i], r.value]] : []))),
    }));
    setFailed(PARTS.filter((_, i) => problems[i]));
  }, [signedOut]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set only after the API answers
    void load();
  }, [load]);

  const section = <P extends Part>(part: P, show: (value: Data[P]) => ReactNode) => {
    const value = data[part] as Data[P] | undefined;
    return (
      <>
        {failed.includes(part) && (
          <Alert variant="destructive" className="mb-3">
            <AlertTitle>{value === undefined ? "This could not be loaded" : "This could not be updated"}</AlertTitle>
            <AlertDescription>
              <Button variant="outline" size="sm" onClick={() => void load()}>Try again</Button>
            </AlertDescription>
          </Alert>
        )}
        {value !== undefined ? show(value) : !failed.includes(part) && <Skeleton className="h-24 w-full" />}
      </>
    );
  };

  return (
    <div className="space-y-8">
      <RefreshControl onChange={() => void load()} onSignedOut={signedOut} />
      {data.sources && !data.sources.some((source) => source.enabled) && (
        <Alert>
          <AlertTitle>Every source is switched off</AlertTitle>
          <AlertDescription>A refresh will run but collect nothing until a source is enabled in sources.yaml.</AlertDescription>
        </Alert>
      )}
      <section aria-label="Summary">{section("dashboard", (d) => <Summary dashboard={d} sources={data.sources} />)}</section>
      <Section title="Sources">{section("sources", (sources) => <Sources sources={sources} />)}</Section>
      <Section title="Recent runs">{section("runs", (runs) => <Runs runs={runs} />)}</Section>
      <Section title="Recent errors">{section("errors", (errors) => <Errors errors={errors} />)}</Section>
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title}>
      <h2 className="mb-3 text-lg font-semibold">{title}</h2>
      {children}
    </section>
  );
}

function Empty({ children }: { children: ReactNode }) {
  return <p className="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">{children}</p>;
}

function Time({ value, missing }: { value: string | null; missing: string }) {
  if (!value) return <span className="text-muted-foreground">{missing}</span>;
  return <time dateTime={value}>{formatAdminTime(value)}</time>;
}

function Metric({ title, value, note }: { title: string; value: ReactNode; note: ReactNode }) {
  return (
    <Card className="gap-2 py-5">
      <CardHeader className="px-5">
        <CardDescription>{title}</CardDescription>
        <CardTitle className="text-2xl tabular-nums">{value}</CardTitle>
      </CardHeader>
      <CardContent className="px-5 text-sm text-muted-foreground">{note}</CardContent>
    </Card>
  );
}

function Summary({ dashboard, sources }: { dashboard: Dashboard; sources?: SourceStatus[] }) {
  const run = dashboard.latest_run;
  const on = sources?.filter((source) => source.enabled).length;
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <Metric title="Articles" value={dashboard.articles_total.toLocaleString("en-IN")}
        note={`${dashboard.articles_last_24h.toLocaleString("en-IN")} collected in the last 24 hours`} />
      <Metric title="Sources switched on" value={on ?? "–"} note={sources ? `of ${sources.length} configured` : ""} />
      <Metric title="Latest run" value={run ? <RunBadge status={run.status} /> : "None yet"}
        note={run ? <Time value={run.started_at} missing="" /> : "Runs appear here once ingestion has started."} />
      <Metric title="New articles in the latest run" value={run ? run.articles_inserted : "–"}
        note={run ? `Found: ${run.articles_found}. Duplicates skipped: ${run.duplicates_skipped}. Failed sources: ${run.error_count}.` : ""} />
    </div>
  );
}

function Sources({ sources }: { sources: SourceStatus[] }) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Source</TableHead>
          <TableHead>State</TableHead>
          <TableHead>Last attempt</TableHead>
          <TableHead>Last success</TableHead>
          <TableHead>Latest error</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {sources.map((source) => (
          <TableRow key={source.code}>
            <TableCell>
              <div lang={source.language ?? undefined} className="font-medium">{source.name}</div>
              <div className="text-xs text-muted-foreground">{source.feed_url}</div>
            </TableCell>
            <TableCell><Badge variant={source.enabled ? "default" : "outline"}>{source.enabled ? "On" : "Off"}</Badge></TableCell>
            <TableCell><Time value={source.last_attempt_at} missing="Never" /></TableCell>
            <TableCell><Time value={source.last_success_at} missing="Never" /></TableCell>
            <TableCell className="min-w-48 whitespace-normal wrap-anywhere">
              {source.last_error
                ? <span className="text-destructive">{source.last_error}</span>
                : <span className="text-muted-foreground">None</span>}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

function Runs({ runs }: { runs: IngestionRun[] }) {
  if (runs.length === 0) return <Empty>No runs yet. Use “Refresh now”, or start the scheduler.</Empty>;
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Started</TableHead>
          <TableHead>Finished</TableHead>
          <TableHead>Result</TableHead>
          <TableHead className="text-right">Found</TableHead>
          <TableHead className="text-right">New</TableHead>
          <TableHead className="text-right">Duplicates</TableHead>
          <TableHead className="text-right">Failed sources</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody className="tabular-nums">
        {runs.map((run) => (
          <TableRow key={run.id}>
            <TableCell><Time value={run.started_at} missing="" /></TableCell>
            <TableCell><Time value={run.completed_at} missing="Not yet" /></TableCell>
            <TableCell><RunBadge status={run.status} /></TableCell>
            <TableCell className="text-right">{run.articles_found}</TableCell>
            <TableCell className="text-right">{run.articles_inserted}</TableCell>
            <TableCell className="text-right">{run.duplicates_skipped}</TableCell>
            <TableCell className="text-right">{run.error_count}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

function Errors({ errors }: { errors: IngestionLog[] }) {
  if (errors.length === 0) return <Empty>No source has failed.</Empty>;
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>When</TableHead>
          <TableHead>Source</TableHead>
          <TableHead>Error</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {errors.map((log) => (
          <TableRow key={log.id}>
            <TableCell><Time value={log.attempted_at} missing="" /></TableCell>
            <TableCell>{log.source.name}</TableCell>
            <TableCell className="min-w-48 whitespace-normal wrap-anywhere">{log.error_message}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
