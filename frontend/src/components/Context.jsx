import { CircleAlert } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { axisScale, axisValue, formatChange, formatPeriod, formatValue } from "../format.js";
import { useChartColors, useHoverPoint } from "../hooks.js";
import { PulseChart } from "./Charts.jsx";
import { ChartTooltip, Freshness, NO_ANIMATION, axisProps, yearTicks } from "./common.jsx";

const NOTES = {
  inflation: "Price shocks hurt confidence and real incomes even when output holds up, as in 2022.",
  bond_spread:
    "Before 2013 a widening spread warned of trouble about three quarters ahead. ECB support has muted it since, so it is watched, not scored.",
  tourist_arrivals: "Moves almost exactly with hotel nights, so it is shown here rather than counted twice in the index.",
  tourist_spending: "In current euros, so inflation flatters the comparison with earlier years.",
};

function MiniChart({ item, data, handlers }) {
  const c = useChartColors();
  const values = data.map((d) => d.value);
  if (item.target !== null) values.push(item.target);
  const y = axisScale(values);
  return (
    <ResponsiveContainer width="100%" height={130}>
      <LineChart data={data} margin={{ top: 8, right: 4, bottom: 0, left: 0 }} {...handlers}>
        <CartesianGrid stroke={c.grid} vertical={false} />
        <XAxis dataKey="period" ticks={yearTicks(data.map((d) => d.period)).filter((_, i) => i % 2 === 0)} tickFormatter={(p) => p.slice(0, 4)} {...axisProps(c)} />
        <YAxis domain={y.domain} ticks={y.ticks} tickFormatter={(v) => axisValue(v, item.unit)} width={44} interval={0} {...axisProps(c)} axisLine={false} />
        {item.target !== null && (
          <ReferenceLine y={item.target} stroke={c["ink-3"]} strokeDasharray="4 3" />
        )}
        <Tooltip cursor={{ stroke: c.axis }} content={() => null} />
        <Line dataKey="value" stroke={c.index} strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: c.surface, strokeWidth: 2 }} {...NO_ANIMATION} />
      </LineChart>
    </ResponsiveContainer>
  );
}

/** One watched series. Hovering the chart shows that month's value in place of the latest. */
function WatchItem({ item }) {
  const data = item.series.map((p) => ({ period: p.period, value: p.value }));
  const [hover, handlers] = useHoverPoint(data);
  const comparison =
    item.target !== null && item.latest_value !== null
      ? `${formatChange(item.latest_value - item.target, "points")} against the ${item.target}% target (dashed line)`
      : `${formatChange(item.change_vs_year_ago, item.compare_as, item.unit)} on a year earlier`;
  return (
    <article className="panel watch-item">
      <h3>{item.name}</h3>
      <p className="big num">{formatValue(hover ? hover.value : item.latest_value, item.unit)}</p>
      <p className="compare">
        {hover ? `${formatPeriod(hover.period)}.` : `${formatPeriod(item.latest_period)}: ${comparison}.`}
      </p>
      <MiniChart item={item} data={data} handlers={handlers} />
      <p className="why">{NOTES[item.id] || item.why}</p>
      <p className="status"><Freshness freshness={item.freshness} /></p>
    </article>
  );
}

export function WatchList({ context, pulse }) {
  if (!context) return null;
  const risks = context.filter((i) => i.role === "risk");
  const tourism = context.filter((i) => i.role === "tourism_detail");
  return (
    <section className="section" aria-labelledby="watch-title">
      <h2 id="watch-title">Also watched</h2>
      <p className="lede">Risks that could knock the recovery off course, more detail on tourism, and a live electricity signal.</p>
      <p className="lede-note"><CircleAlert size={15} aria-hidden="true" />None of these are scored in the index.</p>
      <div className="watch">
        {[...risks, ...tourism].map((item) => <WatchItem key={item.id} item={item} />)}
      </div>
      <PulseChart pulse={pulse} />
    </section>
  );
}

/** The index (averaged per quarter) against GDP scored the same way. */
function ValidationChart({ validation }) {
  const c = useChartColors();
  const gdp = Object.fromEntries(validation.gdp.map((p) => [p.period, p.value]));
  const data = validation.index.map((p) => ({ period: p.period, index: p.value, gdp: gdp[p.period] ?? null }));
  return (
    <>
      <div className="legend" style={{ marginBottom: 4 }}>
        <span><span className="line-key" style={{ color: c.index }} />Recovery Index, quarterly average</span>
        <span><span className="line-key" style={{ color: c.ink }} />Real GDP, scored the same way</span>
      </div>
      <ResponsiveContainer width="100%" height={220}>
        <LineChart data={data} margin={{ top: 10, right: 12, bottom: 0, left: -16 }}>
          <CartesianGrid stroke={c.grid} vertical={false} />
          <XAxis dataKey="period" ticks={data.map((d) => d.period).filter((p) => p.endsWith("Q1"))} tickFormatter={(p) => p.slice(0, 4)} {...axisProps(c)} />
          <YAxis domain={[0, 110]} ticks={[0, 25, 50, 75, 100]} {...axisProps(c)} axisLine={false} />
          <ReferenceLine y={100} stroke={c.axis} />
          <Tooltip cursor={{ stroke: c.axis }} content={<ChartTooltip labelFormatter={formatPeriod} rows={[
            { name: "Recovery Index", color: c.index, get: (d) => d.index, format: (v) => v.toFixed(1) },
            { name: "Real GDP", color: c.ink, get: (d) => d.gdp, format: (v) => v.toFixed(1) },
          ]} />} />
          <Line dataKey="index" stroke={c.index} strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: c.surface, strokeWidth: 2 }} {...NO_ANIMATION} />
          <Line dataKey="gdp" stroke={c.ink} strokeWidth={2} dot={{ r: 3, stroke: c.surface, strokeWidth: 1.5, fill: c.ink }} activeDot={{ r: 5, stroke: c.surface, strokeWidth: 2 }} {...NO_ANIMATION} />
        </LineChart>
      </ResponsiveContainer>
    </>
  );
}

const ASSUMPTIONS = [
  ["Equal weights.", "The four areas count equally, so no single series drives the result and the index stays easy to explain."],
  ["No hindsight.", "Each month is scored only with data up to that month, so a new release does not rewrite earlier scores (official revisions aside)."],
  ["Late releases.", "A value stands in for up to three months while the next one is due. A month is published only when every area has data."],
  ["Weather.", "Electricity demand is adjusted for temperature and working days. Rooftop solar, which grid data does not see, still pulls it down over time."],
  ["Limits.", "The index measures recovery from a sharp fall. Slow, double-dip downturns such as 2008 fit it poorly: there it barely tracks GDP."],
  ["No real fall.", "If no indicator fell further than its normal swing after the chosen month, the headline says so instead of describing a recovery."],
];

export function Method({ validation, status }) {
  const v = validation;
  return (
    <section className="section" aria-labelledby="method-title">
      <h2 id="method-title">How the Recovery Index works</h2>
      <p className="lede">The same four steps run for every indicator and every shock.</p>
      <ol className="steps">
        <li>
          <h4>Set the baseline</h4>
          <p>Normal is the average of the 12 months before the shock. Seasonal series compare each month with the same month.</p>
        </li>
        <li>
          <h4>Measure the normal swing</h4>
          <p>How much the indicator usually moves in a year, from the three years before the shock.</p>
        </li>
        <li>
          <h4>Track the gap</h4>
          <p>Each month: how far below normal it is, and the worst gap so far, using only data available at the time.</p>
        </li>
        <li>
          <h4>Score and combine</h4>
          <p>Indicators are averaged within their area; the four areas count equally. Surveys are kept apart as the Sentiment signal.</p>
        </li>
      </ol>
      <p className="formula">
        Score = 100 × (1 − gap now ÷ worst gap since the shock). A fall smaller than twice the normal swing is treated as noise,
        scores are capped at 110, and indicators where lower is better (unemployment) are flipped.
      </p>
      <div className="grid-2 method-panels">
        <section className="panel" aria-labelledby="gdp-title">
          <div className="panel-head">
            <h3 id="gdp-title">Checked against official GDP</h3>
            <p className="lede">
              {v?.note || "GDP is not available for this shock yet."}
              {v?.correlation !== null && v?.correlation !== undefined && ` Correlation: ${v.correlation.toFixed(2)}.`}
            </p>
          </div>
          {v && v.gdp.length > 1 && <ValidationChart validation={v} />}
        </section>
        <section className="panel" aria-labelledby="assumptions-title">
          <div className="panel-head">
            <h3 id="assumptions-title">Assumptions and limits</h3>
          </div>
          <ul className="assumptions">
            {ASSUMPTIONS.map(([lead, text]) => (
              <li key={lead}><b>{lead}</b> {text}</li>
            ))}
          </ul>
        </section>
      </div>
      <section className="panel sources-panel" aria-labelledby="sources-title">
        <div className="panel-head">
          <h3 id="sources-title">Sources and freshness</h3>
          <p className="lede">Five public sources, no API keys. The service checks for new releases every six hours.</p>
        </div>
        <SourcesTable status={status} />
      </section>
    </section>
  );
}

const SOURCE_NAMES = { eurostat: "Eurostat", ine: "INE", ree: "Red Eléctrica", ecb: "ECB", openmeteo: "Open-Meteo" };

function SourcesTable({ status }) {
  if (!status) return <p className="reason">Loading.</p>;
  return (
    <table className="sources">
      <thead>
        <tr>
          <th scope="col">Series</th>
          <th scope="col">Source</th>
          <th scope="col">Latest data</th>
          <th scope="col" className="col-next">Next release expected</th>
          <th scope="col">Status</th>
        </tr>
      </thead>
      <tbody>
        {status.sources.map((s) => (
          <tr key={s.id}>
            <td>{s.name}</td>
            <td>{SOURCE_NAMES[s.source] || s.source}</td>
            <td className="num">{formatPeriod(s.freshness.latest_period)}</td>
            <td className="num col-next">{s.freshness.next_expected ? `Around ${formatPeriod(s.freshness.next_expected)}` : "n/a"}</td>
            <td><Freshness freshness={s.freshness} /></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
