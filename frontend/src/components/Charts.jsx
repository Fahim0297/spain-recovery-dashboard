import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  LineChart,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { axisScale, axisValue, formatPeriod, signed } from "../format.js";
import { useChartColors } from "../hooks.js";
import { ChartTooltip, NO_ANIMATION, axisProps, yearTicks } from "./common.jsx";

const SCORE_TICKS = [0, 25, 50, 75, 100];
const fmtScore = (v) => v.toFixed(1);

/** Label at the right end of a line: the latest value, in text colour (never the data colour). */
function EndLabel({ x, y, index, count, value, color }) {
  if (index !== count - 1 || value === null || value === undefined) return null;
  return (
    <text x={x + 8} y={y} dy={4} fill={color} fontSize={13} fontWeight={700}>
      {Math.round(value)}
    </text>
  );
}

/** The Recovery Index over time: one line, so nothing overlaps. */
export function IndexChart({ recovery }) {
  const c = useChartColors();
  const data = recovery.index.map((p) => ({ period: p.period, index: p.value }));
  const h = recovery.headline;
  if (!data.length || !h) return null;
  return (
    <section className="panel" aria-labelledby="index-title">
      <div className="panel-head">
        <h3 id="index-title">Recovery Index since the shock</h3>
        <p className="lede">0 = worst point so far, 100 = back to the pre-shock level, capped at 110.</p>
      </div>
      <ResponsiveContainer width="100%" height={300}>
        <ComposedChart data={data} margin={{ top: 16, right: 36, bottom: 4, left: -16 }}>
          <CartesianGrid stroke={c.grid} vertical={false} />
          <XAxis dataKey="period" ticks={yearTicks(data.map((d) => d.period))} tickFormatter={(p) => p.slice(0, 4)} {...axisProps(c)} />
          <YAxis domain={[0, 110]} ticks={SCORE_TICKS} {...axisProps(c)} axisLine={false} />
          <ReferenceLine y={100} stroke={c["ink-3"]} strokeWidth={1}
            label={({ viewBox }) => viewBox.width > 480 && (
              <text x={viewBox.x + 6} y={viewBox.y + 17} fill={c["ink-2"]} fontSize={12}>Pre-shock level</text>
            )} />
          <Tooltip cursor={{ stroke: c.axis }} content={<ChartTooltip rows={[{ name: "Recovery Index", color: c.index, get: (d) => d.index, format: fmtScore }]} />} />
          <Area dataKey="index" stroke="none" fill={c["index-soft"]} {...NO_ANIMATION} />
          <Line dataKey="index" stroke={c.index} strokeWidth={2.5} dot={false} activeDot={{ r: 5, stroke: c.surface, strokeWidth: 2 }}
            label={(props) => <EndLabel {...props} count={data.length} color={c.ink} />} {...NO_ANIMATION} />
          <ReferenceDot x={h.worst_period} y={h.worst_value} r={4} fill={c.index} stroke={c.surface} strokeWidth={2}
            label={{ value: `Lowest: ${Math.round(h.worst_value)} (${formatPeriod(h.worst_period)})`, position: "right", fill: c["ink-2"], fontSize: 12, dx: 4 }} />
        </ComposedChart>
      </ResponsiveContainer>
      <NumbersTable data={data} />
    </section>
  );
}

/** The chart's numbers as a table, for screen readers and anyone who prefers figures. */
function NumbersTable({ data }) {
  return (
    <details className="numbers">
      <summary>Show the numbers</summary>
      <div className="numbers-table">
        <table>
          <thead>
            <tr><th scope="col">Month</th><th scope="col">Recovery Index</th></tr>
          </thead>
          <tbody>
            {[...data].reverse().map((d) => (
              <tr key={d.period}><td>{formatPeriod(d.period)}</td><td>{d.index.toFixed(1)}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

/** One small chart per area of the economy, each against the index, instead of five tangled lines. */
export function GroupPanels({ recovery }) {
  const c = useChartColors();
  const index = Object.fromEntries(recovery.index.map((p) => [p.period, p.value]));
  const periods = recovery.index.map((p) => p.period);
  return (
    <section className="section" aria-labelledby="areas-title">
      <h2 id="areas-title">By area of the economy</h2>
      <p className="lede">Each area counts for a quarter of the index. The grey line is the overall index, for comparison.</p>
      <div className="multiples">
        {recovery.groups.map((g) => {
          const data = g.series.map((p) => ({ period: p.period, group: p.value, index: index[p.period] }));
          return (
            <div className="panel multiple" key={g.id}>
              <h4>
                <span>{g.name}</span>
                <span className="num">{g.latest === null ? "n/a" : Math.round(g.latest)}</span>
              </h4>
              <ResponsiveContainer width="100%" height={130}>
                <LineChart data={data} margin={{ top: 10, right: 6, bottom: 0, left: -30 }}>
                  <CartesianGrid stroke={c.grid} vertical={false} />
                  <XAxis dataKey="period" ticks={yearTicks(periods).filter((_, i) => i % 2 === 0)} tickFormatter={(p) => p.slice(0, 4)} {...axisProps(c)} />
                  <YAxis domain={[0, 110]} ticks={[0, 50, 100]} {...axisProps(c)} axisLine={false} />
                  <ReferenceLine y={100} stroke={c.axis} />
                  <Tooltip cursor={{ stroke: c.axis }} content={<ChartTooltip rows={[
                    { name: g.name, color: c[g.id], get: (d) => d.group, format: fmtScore },
                    { name: "Recovery Index", color: c["ink-3"], get: (d) => d.index, format: fmtScore },
                  ]} />} />
                  <Line dataKey="index" stroke={c["ink-3"]} strokeWidth={1.5} dot={false} {...NO_ANIMATION} />
                  <Line dataKey="group" stroke={c[g.id]} strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: c.surface, strokeWidth: 2 }} {...NO_ANIMATION} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          );
        })}
      </div>
    </section>
  );
}

/** Electricity pulse: last 28 days against a year earlier, weather-adjusted, above or below zero. */
export function PulseChart({ pulse }) {
  const c = useChartColors();
  if (!pulse?.series?.length) {
    return (
      <section className="panel" aria-labelledby="pulse-title">
        <h3 id="pulse-title">Electricity pulse</h3>
        <p className="lede">{pulse?.note || "Loading electricity data."}</p>
      </section>
    );
  }
  const data = pulse.series.map((p) => ({
    period: p.date,
    above: p.adjusted !== null ? Math.max(p.adjusted, 0) : null,
    below: p.adjusted !== null ? Math.min(p.adjusted, 0) : null,
    adjusted: p.adjusted,
    raw: p.raw,
  }));
  const extent = Math.max(4, ...data.map((d) => Math.abs(d.raw ?? 0)), ...data.map((d) => Math.abs(d.adjusted ?? 0)));
  const y = axisScale([-extent, extent], { includeZero: true });
  const monthStarts = data.filter((d) => d.period.endsWith("-01")).map((d) => d.period);
  const quarterTicks = monthStarts.filter((p) => ["01", "04", "07", "10"].includes(p.slice(5, 7)));
  return (
    <section className="panel" aria-labelledby="pulse-title">
      <div className="panel-head">
        <h3 id="pulse-title">Electricity pulse</h3>
        <p className="lede">
          Demand over the last 28 days against the same days a year earlier, adjusted for weather.
          Latest: <b className="num">{signed(pulse.adjusted_change)}%</b> to {formatPeriod(pulse.latest_date)}.
        </p>
      </div>
      <ResponsiveContainer width="100%" height={240}>
        <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 4, left: -18 }}>
          <CartesianGrid stroke={c.grid} vertical={false} />
          <XAxis dataKey="period" ticks={quarterTicks} tickFormatter={(p) => formatPeriod(p.slice(0, 7))} {...axisProps(c)} />
          <YAxis domain={y.domain} ticks={y.ticks} tickFormatter={(v) => axisValue(v, "%")} {...axisProps(c)} axisLine={false} />
          <ReferenceLine y={0} stroke={c["ink-3"]} />
          <Tooltip cursor={{ stroke: c.axis }} content={<ChartTooltip labelFormatter={formatPeriod} rows={[
            { name: "Adjusted for weather", color: c.index, get: (d) => d.adjusted, format: (v) => `${signed(v)}%` },
            { name: "Before adjustment", color: c["ink-3"], get: (d) => d.raw, format: (v) => `${signed(v)}%` },
          ]} />} />
          <Area dataKey="above" stroke="none" fill={c.above} fillOpacity={0.35} {...NO_ANIMATION} />
          <Area dataKey="below" stroke="none" fill={c.below} fillOpacity={0.35} {...NO_ANIMATION} />
          <Line dataKey="adjusted" stroke={c.ink} strokeWidth={1.5} dot={false} {...NO_ANIMATION} />
          <Line dataKey="raw" stroke={c["ink-3"]} strokeWidth={1.5} strokeDasharray="3 3" dot={false} {...NO_ANIMATION} />
        </ComposedChart>
      </ResponsiveContainer>
      <div className="legend" style={{ marginTop: 6 }}>
        <span><span className="line-key" style={{ color: c.ink }} />Adjusted for weather</span>
        <span><span className="line-key" style={{ color: c["ink-3"], borderTopStyle: "dashed" }} />Before adjustment</span>
        <span><span className="key" style={{ background: c.above, opacity: 0.6 }} />Above last year</span>
        <span><span className="key" style={{ background: c.below, opacity: 0.6 }} />Below last year</span>
      </div>
    </section>
  );
}
