import { AlertTriangle, CheckCircle2, CircleHelp, Clock, MinusCircle } from "lucide-react";

import { formatPeriod } from "../format.js";

// Shared chart settings: quiet axes, no animation, consistent type.
export const axisProps = (c) => ({
  stroke: c.axis,
  tick: { fill: c["ink-2"], fontSize: 12 },
  tickLine: false,
});

export const NO_ANIMATION = { isAnimationActive: false };

/** Every January in a list of monthly periods, for year ticks. */
export function yearTicks(periods) {
  // the first month (2020-01) or quarter (2020Q1) of each year
  const starts = periods.filter((p) => p.endsWith("-01") || p.endsWith("Q1"));
  // Over ten years, label every other year so the labels never crowd
  return starts.length > 10 ? starts.filter((p) => Number(p.slice(0, 4)) % 2 === 0) : starts;
}

/** Tooltip: period, then one row per series with a line key, value in tabular figures. */
export function ChartTooltip({ active, payload, label, rows, labelFormatter = formatPeriod }) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  return (
    <div className="chart-tooltip">
      <div className="title">{labelFormatter(label)}</div>
      {rows
        .map((row) => ({ ...row, value: row.get(point) }))
        .filter((row) => row.value !== null && row.value !== undefined)
        .map((row) => (
          <div className="row" key={row.name}>
            <span>
              <span className="line-key" style={{ color: row.color, borderTopStyle: row.dashed ? "dashed" : "solid" }} />
              {row.name}
            </span>
            <b>{row.format ? row.format(row.value) : row.value}</b>
          </div>
        ))}
    </div>
  );
}

const STATUS = {
  ok: { Icon: CheckCircle2, label: "Up to date" },
  late: { Icon: Clock, label: "Release overdue" },
  stale: { Icon: AlertTriangle, label: "Saved data" },
  missing: { Icon: MinusCircle, label: "No data" },
};

/** Freshness: an icon and a label (never colour alone), details on hover. */
export function Freshness({ freshness }) {
  const { Icon, label } = STATUS[freshness?.status] || STATUS.missing;
  const lines = [];
  if (freshness?.latest_period) lines.push(`Latest data: ${formatPeriod(freshness.latest_period)}`);
  if (freshness?.next_expected) lines.push(`Next release expected around ${formatPeriod(freshness.next_expected)}`);
  if (freshness?.status === "stale" && freshness.last_error) lines.push(`Last attempt failed: ${freshness.last_error}`);
  return (
    <span className={`badge ${freshness?.status || "missing"}`} title={lines.join("\n")}>
      <Icon size={15} aria-hidden="true" />
      {label}
    </span>
  );
}

/** Small round link to the method section, for anyone wondering what the index means. */
export function HelpLink({ to = "method-title", label = "How the Recovery Index works" }) {
  return (
    <a className="help-link" href={`#${to}`} aria-label={label} title={label}>
      <CircleHelp size={18} aria-hidden="true" />
    </a>
  );
}
