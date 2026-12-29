"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { BarChart3Icon } from "lucide-react";
import { useState, type ReactNode } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
  PreviewNotice,
} from "@/components/common/states";
import { SelectField } from "@/components/forms/fields";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { type Overview, percent, useOverview, weekLabel } from "@/lib/api/analytics";
import { CANCEL_REASONS, CLASSIFICATIONS } from "@/lib/api/gmail";

const STAGES: Record<string, string> = {
  saved: "Saved",
  applied: "Applied",
  interview: "Interview",
  offer: "Offer",
};
const SERIES = [
  { key: "applied", label: "Applications", color: "var(--series-1)" },
  { key: "emails_sent", label: "Emails sent", color: "var(--series-2)" },
  { key: "replies", label: "Replies", color: "var(--series-3)" },
] as const;
const AXIS = { stroke: "var(--muted-foreground)", fontSize: 12, tickLine: false, axisLine: false };
const TOOLTIP = {
  contentStyle: {
    background: "var(--popover)",
    border: "1px solid var(--border)",
    borderRadius: 8,
    color: "var(--popover-foreground)",
    fontSize: 12,
  },
  cursor: { fill: "var(--muted)", stroke: "var(--border)" },
};

export function AnalyticsView() {
  const signedIn = useSignedIn();
  const [weeks, setWeeks] = useState("12");
  const overview = useOverview(Number(weeks));
  const data = overview.data;
  const empty = data && data.funnel.every((s) => s.count === 0) && data.outreach.emails_sent === 0;
  return (
    <div className="grid gap-5">
      <PageHeader
        title="Analytics"
        description="Computed from your own applications, emails and replies. Nothing here is estimated."
        actions={
          <div className="w-40">
            <SelectField
              label="Period"
              value={weeks}
              options={["8", "12", "26", "52"].map((w) => ({ value: w, label: `Last ${w} weeks` }))}
              onChange={(v) => setWeeks(v || "12")}
            />
          </div>
        }
      />
      <PreviewNotice />
      {signedIn && overview.isPending ? <LoadingRows rows={6} /> : null}
      {overview.isError ? <ErrorState error={overview.error} /> : null}
      {empty ? (
        <EmptyState icon={BarChart3Icon} title="No activity yet">
          Charts fill in as you save opportunities, apply and send emails.
        </EmptyState>
      ) : null}
      {data && !empty ? <Charts data={data} /> : null}
    </div>
  );
}

function Stat({ label, value, detail }: { label: string; value: string; detail?: string }) {
  return (
    <div className="grid content-start gap-1 rounded-lg border p-3">
      <span className="text-xs text-muted-foreground">{label}</span>
      <span className="text-2xl font-semibold tabular-nums">{value}</span>
      {detail ? <span className="text-xs text-muted-foreground">{detail}</span> : null}
    </div>
  );
}

function ChartCard({
  title,
  children,
  table,
}: {
  title: string;
  children: ReactNode;
  table: ReactNode;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-3">
        {children}
        <details className="text-sm">
          <summary className="cursor-pointer text-muted-foreground">Show as table</summary>
          <div className="mt-2 overflow-x-auto">{table}</div>
        </details>
      </CardContent>
    </Card>
  );
}

function Table({ head, rows }: { head: string[]; rows: (string | number)[][] }) {
  return (
    <table className="w-full text-left text-sm">
      <thead className="text-muted-foreground">
        <tr>
          {head.map((h) => (
            <th key={h} className="py-1 pr-4 font-normal">
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody className="tabular-nums">
        {rows.map((row) => (
          <tr key={String(row[0])} className="border-t">
            {row.map((cell, i) => (
              <td key={i} className="py-1 pr-4">
                {cell}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Charts({ data }: { data: Overview }) {
  const o = data.outreach;
  const applied = data.funnel.find((s) => s.stage === "applied")?.count ?? 0;
  const interviews = data.funnel.find((s) => s.stage === "interview")?.count ?? 0;
  const funnel = data.funnel.map((s) => ({ ...s, label: STAGES[s.stage] ?? s.stage }));
  const weekly = data.weekly.map((w) => ({ ...w, label: weekLabel(w.week) }));
  const outcomes = Object.entries(data.outreach.classifications)
    .map(([key, count]) => ({ key, label: CLASSIFICATIONS[key] ?? key, count }))
    .sort((a, b) => b.count - a.count);
  return (
    <>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Applied" value={String(applied)} />
        <Stat
          label="Interviews"
          value={String(interviews)}
          detail={`${percent(data.rates.application_to_interview)} of applications`}
        />
        <Stat label="Emails sent" value={String(o.emails_sent)} />
        <Stat
          label="Reply rate"
          value={percent(o.reply_rate)}
          detail={`${o.replied_conversations} of ${o.conversations} conversations`}
        />
        <Stat
          label="Positive replies"
          value={percent(o.positive_rate)}
          detail={`${o.positive_conversations} conversations`}
        />
        <Stat
          label="Bounce rate"
          value={percent(o.bounce_rate)}
          detail={`${o.bounced_conversations} bounced`}
        />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <ChartCard
          title="Application funnel"
          table={<Table head={["Stage", "Count"]} rows={funnel.map((s) => [s.label, s.count])} />}
        >
          <div className="h-56" role="img" aria-label="Application funnel bar chart">
            <ResponsiveContainer>
              <BarChart data={funnel} layout="vertical" margin={{ left: 8, right: 32 }}>
                <XAxis type="number" allowDecimals={false} hide />
                <YAxis type="category" dataKey="label" width={72} {...AXIS} />
                <Tooltip {...TOOLTIP} formatter={(v) => [v, "Count"]} />
                <Bar
                  dataKey="count"
                  fill="var(--series-1)"
                  radius={[0, 4, 4, 0]}
                  barSize={20}
                  label={{ position: "right", fill: "var(--foreground)", fontSize: 12 }}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
        <ChartCard
          title="Reply outcomes"
          table={
            <Table head={["Outcome", "Messages"]} rows={outcomes.map((r) => [r.label, r.count])} />
          }
        >
          {outcomes.length === 0 ? (
            <p className="text-sm text-muted-foreground">No replies yet.</p>
          ) : (
            <div className="h-56" role="img" aria-label="Reply outcomes bar chart">
              <ResponsiveContainer>
                <BarChart data={outcomes} layout="vertical" margin={{ left: 8, right: 32 }}>
                  <XAxis type="number" allowDecimals={false} hide />
                  <YAxis type="category" dataKey="label" width={116} {...AXIS} />
                  <Tooltip {...TOOLTIP} formatter={(v) => [v, "Messages"]} />
                  <Bar
                    dataKey="count"
                    fill="var(--series-1)"
                    radius={[0, 4, 4, 0]}
                    barSize={16}
                    label={{ position: "right", fill: "var(--foreground)", fontSize: 12 }}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </ChartCard>
      </div>
      <ChartCard
        title="Weekly activity"
        table={
          <Table
            head={["Week of", ...SERIES.map((s) => s.label)]}
            rows={weekly.map((w) => [w.label, w.applied, w.emails_sent, w.replies])}
          />
        }
      >
        <div
          className="h-72"
          role="img"
          aria-label="Weekly applications, emails sent and replies line chart"
        >
          <ResponsiveContainer>
            <LineChart data={weekly} margin={{ top: 8, right: 16, left: -16 }}>
              <CartesianGrid vertical={false} stroke="var(--border)" />
              <XAxis dataKey="label" {...AXIS} minTickGap={16} />
              <YAxis allowDecimals={false} {...AXIS} />
              <Tooltip
                {...TOOLTIP}
                cursor={{ stroke: "var(--muted-foreground)", strokeDasharray: "3 3" }}
              />
              <Legend
                iconType="plainline"
                wrapperStyle={{ fontSize: 12 }}
                formatter={(value) => <span className="text-foreground">{value}</span>}
              />
              {SERIES.map((s) => (
                <Line
                  key={s.key}
                  type="linear"
                  dataKey={s.key}
                  name={s.label}
                  stroke={s.color}
                  strokeWidth={2}
                  dot={false}
                  activeDot={{ r: 4, stroke: "var(--card)", strokeWidth: 2 }}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      </ChartCard>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Where applications came from</CardTitle>
          </CardHeader>
          <CardContent>
            {data.sources.length ? (
              <Table
                head={["Source", "Tracked", "Applied"]}
                rows={data.sources.map((s) => [s.source, s.applications, s.applied])}
              />
            ) : (
              <p className="text-sm text-muted-foreground">No applications yet.</p>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Follow-ups</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-3">
            <Table head={["Status", "Count"]} rows={Object.entries(data.follow_ups.by_status)} />
            {Object.keys(data.follow_ups.cancel_reasons).length ? (
              <Table
                head={["Cancelled because", "Count"]}
                rows={Object.entries(data.follow_ups.cancel_reasons).map(([k, v]) => [
                  CANCEL_REASONS[k] ?? k,
                  v,
                ])}
              />
            ) : null}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Metered usage</CardTitle>
          </CardHeader>
          <CardContent>
            {Object.keys(data.usage).length ? (
              <Table
                head={["Action", "Today", "30 days"]}
                rows={Object.entries(data.usage).map(([k, v]) => [
                  k.replaceAll("_", " "),
                  v.today,
                  v.last_30_days,
                ])}
              />
            ) : (
              <p className="text-sm text-muted-foreground">No AI, lookup or send usage yet.</p>
            )}
          </CardContent>
        </Card>
      </div>
    </>
  );
}
