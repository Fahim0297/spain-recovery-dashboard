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

import { axisScale, axisValue, formatChange, formatPeriod, signed } from "../format.js";
import { useChartColors } from "../hooks.js";
import { ChartTooltip, HelpLink, NO_ANIMATION, axisProps, yearTicks } from "./common.jsx";

const SCORE_TICKS = [0, 25, 50, 75, 100];
const fmtScore = (v) => v.toFixed(1);
const LABEL_BESIDE_BELOW = 25; // a low under this sits near the axis: label beside it, not below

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
        <h3 id="index-title" className="with-help">
          Recovery Index since the shock
          <HelpLink to="method-title" label="How the Recovery Index works" />
        </h3>
        <p className="lede">100 = back to the pre-shock level, capped at 110.</p>
      </div>
      <ResponsiveContainer width="100%" height={300}>
        <ComposedChart data={data} margin={{ top: 16, right: 36, bottom: 4, left: -16 }}>
          <CartesianGrid stroke={c.grid} vertical={false} />
          <XAxis dataKey="period" ticks={yearTicks(data.map((d) => d.period))} tickFormatter={(p) => p.slice(0, 4)} {...axisProps(c)} />
          <YAxis domain={[0, 110]} ticks={SCORE_TICKS} {...axisProps(c)} axisLine={false} />
          <ReferenceLine y={100} stroke={c["ink-3"]} strokeWidth={1} />
          <Tooltip cursor={{ stroke: c.axis }} content={<ChartTooltip rows={[{ name: "Recovery Index", color: c.index, get: (d) => d.index, format: fmtScore }]} />} />
          <Area dataKey="index" stroke="none" fill={c["index-soft"]} {...NO_ANIMATION} />
          <Line dataKey="index" stroke={c.index} strokeWidth={2.5} dot={false} activeDot={{ r: 5, stroke: c.surface, strokeWidth: 2 }}
            label={(props) => <EndLabel {...props} count={data.length} color={c.ink} />} {...NO_ANIMATION} />
          {!h.steady && (
            <ReferenceDot x={h.worst_period} y={h.worst_value} r={4} fill={c.index} stroke={c.surface} strokeWidth={2}
              label={({ viewBox }) => (
                // Beside the point when it sits near the bottom; otherwise just below it, clear of the line
                <text
                  x={viewBox.x + viewBox.width / 2 + 9}
                  y={viewBox.y + viewBox.height / 2 + (h.worst_value < LABEL_BESIDE_BELOW ? 4 : 18)}
                  fill={c["ink-2"]}
                  fontSize={12}
                >
                  Lowest: {Math.round(h.worst_value)} ({formatPeriod(h.worst_period)})
                </text>
              )} />
          )}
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

/**
 * The indicator hit hardest by the chosen shock, picked from the data: the one that moved
 * furthest outside its normal range (see hardest_hit in the backend). Shows its change
 * against the pre-shock level with the normal range shaded.
 */
export function HardestHitPanel({ hit, window }) {
  const c = useChartColors();
  if (!hit) {
    return (
      <section className="panel" aria-labelledby="hit-title">
        <h3 id="hit-title">Hit hardest</h3>
        <p className="lede">Not enough data for this shock yet.</p>
      </section>
    );
  }
  const range = hit.normal_range;
  const data = hit.series.map((p) => ({ period: p.period, change: p.value, band: range ? [-range, range] : null }));
  const y = axisScale([...data.map((d) => d.change), range ?? 0, -(range ?? 0)], { includeZero: true });
  const unit = hit.compare_as === "points" ? "" : "%";
  const change = (v) => formatChange(v, hit.compare_as, hit.unit);
  const times = Math.round(hit.times_normal_range);
  let why;
  if (!hit.left_normal_range) {
    why = "No indicator moved outside its usual ups and downs (the shaded band) after this month. This one came closest.";
  } else if (hit.role === "risk") {
    why = "None of the indicators in the index moved outside its usual ups and downs (the shaded band). This one did.";
  } else if (times >= 2) {
    why = `Of all the indicators, this one took the biggest hit compared with its usual ups and downs. At worst it was ${times} times as far from its pre-shock level as the shaded band reaches.`;
  } else {
    why = "Of all the indicators, this one took the biggest hit compared with its usual ups and downs: it moved past the edge of the shaded band.";
  }
  return (
    <section className="panel" aria-labelledby="hit-title">
      <div className="panel-head">
        <h3 id="hit-title">{hit.left_normal_range ? "Hit hardest" : "Biggest move"}: {hit.name}</h3>
        <p className="stat">
          <span className="num">{change(hit.worst_change)}</span> at worst ({formatPeriod(hit.worst_period)}); now{" "}
          {change(hit.latest_change)} against its pre-shock level ({formatPeriod(hit.latest_period)})
        </p>
        <p className="lede">{why}</p>
      </div>
      <div className="legend" style={{ marginBottom: 4 }}>
        <span><span className="line-key" style={{ color: c.index }} />Change against the pre-shock level</span>
        {range ? <span><span className="key" style={{ background: c["index-soft"], outline: `1px solid ${c.axis}` }} />Normal range</span> : null}
      </div>
      <ResponsiveContainer width="100%" height={236}>
        <ComposedChart data={data} margin={{ top: 10, right: 12, bottom: 0, left: -10 }}>
          <CartesianGrid stroke={c.grid} vertical={false} />
          <XAxis dataKey="period" ticks={yearTicks(data.map((d) => d.period))} tickFormatter={(p) => p.slice(0, 4)} interval="preserveStartEnd" {...axisProps(c)} />
          <YAxis domain={y.domain} ticks={y.ticks} tickFormatter={(v) => axisValue(v, unit)} width={48} {...axisProps(c)} axisLine={false} />
          <Area dataKey="band" stroke="none" fill={c["index-soft"]} {...NO_ANIMATION} />
          <ReferenceLine y={0} stroke={c["ink-3"]} />
          <ReferenceLine x={window.shock} stroke={c.axis} strokeDasharray="3 3" label={{ value: "Shock", position: "insideTopRight", fill: c["ink-2"], fontSize: 12 }} />
          <Tooltip cursor={{ stroke: c.axis }} content={<ChartTooltip rows={[
            { name: hit.name, color: c.index, get: (d) => d.change, format: change },
          ]} />} />
          <Line dataKey="change" stroke={c.index} strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: c.surface, strokeWidth: 2 }} {...NO_ANIMATION} />
          <ReferenceDot x={hit.worst_period} y={hit.worst_change} r={4} fill={c.index} stroke={c.surface} strokeWidth={2} />
        </ComposedChart>
      </ResponsiveContainer>
    </section>
  );
}

/** One chart per category of the economy, each against the index. */
function AreaPanel({ group, index, periods }) {
  const c = useChartColors();
  const data = group.series.map((p) => ({ period: p.period, group: p.value, index: index[p.period] }));
  return (
    <div className="panel multiple">
      <div className="multiple-head">
        <h4>{group.name}</h4>
        <span className="num big">{group.latest === null ? "n/a" : Math.round(group.latest)}</span>
      </div>
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={data} margin={{ top: 12, right: 8, bottom: 0, left: -24 }}>
          <CartesianGrid stroke={c.grid} vertical={false} />
          <XAxis dataKey="period" ticks={yearTicks(periods)} tickFormatter={(p) => p.slice(0, 4)} {...axisProps(c)} />
          <YAxis domain={[0, 110]} ticks={SCORE_TICKS} {...axisProps(c)} axisLine={false} />
          <ReferenceLine y={100} stroke={c.axis} />
          <Tooltip cursor={{ stroke: c.axis }} content={<ChartTooltip rows={[
            { name: group.name, color: c[group.id], get: (d) => d.group, format: fmtScore },
            { name: "Recovery Index", color: c["ink-3"], get: (d) => d.index, format: fmtScore },
          ]} />} />
          <Line dataKey="index" stroke={c["ink-3"]} strokeWidth={1.5} dot={false} activeDot={{ r: 3, stroke: c.surface, strokeWidth: 2, fill: c["ink-3"] }} {...NO_ANIMATION} />
          <Line dataKey="group" stroke={c[group.id]} strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: c.surface, strokeWidth: 2 }} {...NO_ANIMATION} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function GroupPanels({ recovery }) {
  const index = Object.fromEntries(recovery.index.map((p) => [p.period, p.value]));
  const periods = recovery.index.map((p) => p.period);
  return (
    <section className="section" aria-labelledby="categories-title">
      <h2 id="categories-title">By category of economy</h2>
      <p className="lede">Each category counts for a quarter of the index. The grey line is the overall index, for comparison.</p>
      <div className="multiples">
        {recovery.groups.map((g) => <AreaPanel key={g.id} group={g} index={index} periods={periods} />)}
      </div>
    </section>
  );
}

/** Electricity pulse: last 28 days against a year earlier, weather-adjusted, above or below zero. */
export function PulseChart({ pulse }) {
  const c = useChartColors();
  if (!pulse?.series?.length) {
    return (
      <section className="panel pulse-panel" aria-labelledby="pulse-title">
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
    <section className="panel pulse-panel" aria-labelledby="pulse-title">
      <div className="panel-head">
        <h3 id="pulse-title">Electricity pulse: the latest weeks</h3>
        {pulse.adjusted_change !== null ? (
          <p className="stat">
            <span className="num">{signed(pulse.adjusted_change)}%</span> on a year earlier, adjusted for weather (28 days to {formatPeriod(pulse.latest_date)})
          </p>
        ) : pulse.raw_change !== null ? (
          <p className="stat">
            <span className="num">{signed(pulse.raw_change)}%</span> on a year earlier, before weather adjustment (28 days to {formatPeriod(pulse.latest_date)})
          </p>
        ) : null}
        <p className="lede">Daily grid data against the same days a year earlier. It does not change with the shock chosen.</p>
      </div>
      <ResponsiveContainer width="100%" height={240}>
        <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 4, left: -18 }}>
          <CartesianGrid stroke={c.grid} vertical={false} />
          <XAxis dataKey="period" ticks={quarterTicks} tickFormatter={(p) => formatPeriod(p.slice(0, 7))} {...axisProps(c)} />
          <YAxis domain={y.domain} ticks={y.ticks} tickFormatter={(v) => axisValue(v, "%")} {...axisProps(c)} axisLine={false} />
          <ReferenceLine y={0} stroke={c["ink-3"]} />
          <Tooltip cursor={{ stroke: c.axis }} content={<ChartTooltip labelFormatter={formatPeriod} rows={[
            { name: "Adjusted for weather", color: c.ink, get: (d) => d.adjusted, format: (v) => `${signed(v)}%` },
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
        <span><span className="key" style={{ background: c.above, opacity: 0.6 }} />Above a year earlier</span>
        <span><span className="key" style={{ background: c.below, opacity: 0.6 }} />Below a year earlier</span>
      </div>
    </section>
  );
}
