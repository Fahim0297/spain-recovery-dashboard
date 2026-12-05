import { ArrowDownRight, ArrowUpRight, ChevronRight, CircleAlert } from "lucide-react";
import { Fragment, useState } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { axisScale, axisValue, formatChange, formatPeriod, formatValue } from "../format.js";
import { useApi, useChartColors } from "../hooks.js";
import { isBetter, LAGGING_BELOW } from "../insight.js";
import { ChartTooltip, Freshness, NO_ANIMATION, axisProps, yearTicks } from "./common.jsx";

function Sparkline({ indicatorId, query, color }) {
  const { data } = useApi(`/api/indicators/${indicatorId}?${query}`);
  const points = (data?.series || []).filter((p) => p.score !== null);
  if (!points.length) return <span className="reason">n/a</span>;
  return (
    <div style={{ width: 120, height: 30 }} aria-hidden="true">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={points} margin={{ top: 3, right: 2, bottom: 3, left: 2 }}>
          <YAxis domain={[0, 110]} hide />
          <ReferenceLine y={100} stroke="var(--axis)" />
          <Line dataKey="score" stroke={color} strokeWidth={1.5} dot={false} {...NO_ANIMATION} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function ScoreCell({ indicator }) {
  if (!indicator.available) return <span className="reason">Not scored: {indicator.reason}</span>;
  const score = indicator.latest_score;
  const lagging = score < LAGGING_BELOW;
  return (
    <div className="score">
      <span className="num">{Math.round(score)}</span>
      <span className="score-bar" aria-hidden="true">
        <span className={`fill ${lagging ? "lagging" : ""}`} style={{ width: `${(score / 110) * 100}%` }} />
        <span className="goal" style={{ left: `${(100 / 110) * 100}%` }} />
      </span>
    </div>
  );
}

function ChangeCell({ indicator }) {
  const change = indicator.change_vs_baseline;
  if (change === null || change === undefined) return <span className="reason">n/a</span>;
  const better = isBetter(change, indicator.higher_is_better);
  const Arrow = change >= 0 ? ArrowUpRight : ArrowDownRight;
  return (
    <span className={`change num ${better === true ? "better" : better === false ? "worse" : ""}`}>
      <Arrow size={15} aria-hidden="true" />
      {formatChange(change, indicator.compare_as, indicator.unit)}
      {better !== null && (
        <span className="visually-hidden">{better ? ", better than before the shock" : ", worse than before the shock"}</span>
      )}
    </span>
  );
}

/** Drill-down: change against the pre-shock level, with the normal range shaded. */
function IndicatorDetail({ indicator, query, window, weatherNote }) {
  const c = useChartColors();
  const { data, error } = useApi(`/api/indicators/${indicator.id}?${query}`);
  if (error) return <p className="reason">Could not load this indicator: {error.message}</p>;
  if (!data) return <p className="reason">Loading.</p>;
  const range = data.normal_range;
  const axisUnit = indicator.compare_as === "points" ? "" : "%";
  const points = data.series
    .filter((p) => p.change_vs_baseline !== null)
    .map((p) => ({ period: p.period, change: p.change_vs_baseline, band: range ? [-range, range] : null, score: p.score }));
  const latestRaw = [...data.series].reverse().find((p) => p.raw !== null);
  const y = axisScale([...points.map((p) => p.change), range ?? 0, -(range ?? 0)], { includeZero: true });
  return (
    <div className="detail">
      <div>
        <p className="small muted" style={{ marginBottom: 6 }}>
          Change against the pre-shock level (the 0 line){indicator.compare_as === "points" ? ", in points" : ""}. The shaded band is
          the normal range: twice the usual year-to-year swing.{indicator.higher_is_better ? "" : " Lower is better here."}
        </p>
        {points.length ? (
          <ResponsiveContainer width="100%" height={220}>
            <ComposedChart data={points} margin={{ top: 10, right: 12, bottom: 0, left: -10 }}>
              <CartesianGrid stroke={c.grid} vertical={false} />
              <XAxis dataKey="period" ticks={yearTicks(points.map((p) => p.period))} tickFormatter={(p) => p.slice(0, 4)} {...axisProps(c)} />
              <YAxis domain={y.domain} ticks={y.ticks} tickFormatter={(v) => axisValue(v, axisUnit)} {...axisProps(c)} axisLine={false} width={48} />
              <Area dataKey="band" stroke="none" fill={c["index-soft"]} {...NO_ANIMATION} />
              <ReferenceLine y={0} stroke={c["ink-3"]} />
              <ReferenceLine x={window.shock} stroke={c.axis} strokeDasharray="3 3" label={{ value: "Shock", position: "insideTopRight", fill: c["ink-2"], fontSize: 12 }} />
              <Tooltip cursor={{ stroke: c.axis }} content={<ChartTooltip rows={[
                { name: "Change", color: c.index, get: (d) => d.change, format: (v) => formatChange(v, indicator.compare_as) },
                { name: "Score", color: c["ink-3"], get: (d) => d.score, format: (v) => v.toFixed(0) },
              ]} />} />
              <Line dataKey="change" stroke={c.index} strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: c.surface, strokeWidth: 2 }} {...NO_ANIMATION} />
            </ComposedChart>
          </ResponsiveContainer>
        ) : (
          <p className="reason">{indicator.reason || "No history for this shock."}</p>
        )}
      </div>
      <div className="small">
        <p><b>Why it is here.</b> {indicator.why}</p>
        {latestRaw && (
          <p>
            <b>Latest published value.</b> {formatValue(latestRaw.raw, indicator.unit)} ({formatPeriod(latestRaw.period)}).
          </p>
        )}
        {indicator.id === "electricity_demand" && weatherNote && <p><b>Weather model.</b> {weatherNote}.</p>}
        <p>
          <a href={indicator.source_url} target="_blank" rel="noreferrer">View the source data</a>
        </p>
      </div>
    </div>
  );
}

function Row({ indicator, groupName, query, window, weatherNote, colSpan }) {
  const [open, setOpen] = useState(false);
  const color = indicator.group ? `var(--${indicator.group})` : "var(--ink-2)";
  return (
    <Fragment>
      <tr className={open ? "expanded" : ""}>
        <td className="name-cell">
          <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>
            <ChevronRight size={16} className="chevron" aria-hidden="true" />
            {indicator.name}
          </button>
          <span className="group-tag">
            <span className="key" style={{ background: color }} />
            {groupName || ""}
          </span>
        </td>
        <td className="col-trend"><Sparkline indicatorId={indicator.id} query={query} color={color} /></td>
        <td className="score-cell"><ScoreCell indicator={indicator} /></td>
        <td><ChangeCell indicator={indicator} /></td>
        <td className="col-latest num">{formatPeriod(indicator.latest_period)}</td>
        <td className="col-status"><Freshness freshness={indicator.freshness} /></td>
      </tr>
      {open && (
        <tr className="detail-row">
          <td colSpan={colSpan}>
            <IndicatorDetail indicator={indicator} query={query} window={window} weatherNote={weatherNote} />
          </td>
        </tr>
      )}
    </Fragment>
  );
}

const SORTS = {
  weakest: { label: "Weakest first", fn: () => (a, b) => (a.latest_score ?? 999) - (b.latest_score ?? 999) },
  category: { label: "By category", fn: (order) => (a, b) => order.indexOf(a.group) - order.indexOf(b.group) },
};

export function IndicatorTable({ recovery, query }) {
  const [sort, setSort] = useState("weakest");
  const groupNames = Object.fromEntries(recovery.groups.map((g) => [g.id, g.name]));
  const order = recovery.groups.map((g) => g.id);
  const index = recovery.indicators.filter((i) => i.role === "index").sort(SORTS[sort].fn(order));
  const sentiment = recovery.indicators.filter((i) => i.role === "sentiment");
  const props = { query, window: recovery.window, weatherNote: recovery.weather_note, colSpan: 6 };
  return (
    <section className="section" aria-labelledby="indicators-title">
      <h2 id="indicators-title">Indicators</h2>
      <div className="intro-lines">
        <p><b>Score:</b> how much of its lost ground each indicator has won back. The tick marks 100, and blue bars are still under 90.</p>
        <p><b>Change:</b> where it stands against its pre-shock level.</p>
        <p className="hint"><CircleAlert size={15} aria-hidden="true" />Open a row for its history and sources.</p>
      </div>
      <div className="panel" style={{ paddingTop: 12 }}>
        <div className="table-tools">
          <span className="small muted">{index.length} hard-data indicators make up the index</span>
          <div role="group" aria-label="Sort indicators" style={{ display: "flex", gap: 6 }}>
            {Object.entries(SORTS).map(([key, s]) => (
              <button key={key} type="button" className="pill" aria-pressed={sort === key} onClick={() => setSort(key)}>
                {s.label}
              </button>
            ))}
          </div>
        </div>
        <table className="indicators">
          <thead>
            <tr>
              <th scope="col">Indicator</th>
              <th scope="col" className="col-trend">Score since the shock</th>
              <th scope="col">Score</th>
              <th scope="col">Change vs pre-shock</th>
              <th scope="col" className="col-latest">Latest data</th>
              <th scope="col" className="col-status">Status</th>
            </tr>
          </thead>
          <tbody>
            {index.map((i) => <Row key={i.id} indicator={i} groupName={groupNames[i.group]} {...props} />)}
            <tr className="subhead">
              <td colSpan={6}>Sentiment signal: surveys, shown for context and not part of the index</td>
            </tr>
            {sentiment.map((i) => <Row key={i.id} indicator={i} groupName={groupNames[i.group]} {...props} />)}
          </tbody>
        </table>
      </div>
    </section>
  );
}
