import { CircleAlert } from "lucide-react";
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

import { axisScale, axisValue, formatChange, formatCorrelation, formatPeriod, formatValue } from "../format.js";
import { useChartColors, useHoverPoint } from "../hooks.js";
import { weightSummary } from "../insight.js";
import { PulseChart } from "./Charts.jsx";
import { ChartTooltip, Freshness, NO_ANIMATION, axisProps, yearTicks } from "./common.jsx";

const NOTES = {
  inflation: "A price shock can hit households without any fall in output: in 2022 GDP kept growing while consumer confidence fell sharply.",
  bond_spread:
    "Before 2013 a wider spread went with weaker GDP growth for up to a year after. That early warning has faded since, so it is watched, not scored.",
  tourist_arrivals: "Its year-on-year changes track hotel nights closely, so it is shown here rather than counted twice in the index.",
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
  ["Equal weights.", "The four categories count equally, so no single series drives the result and the index stays easy to explain. The weight test below checks how much this matters."],
  ["No hindsight.", "A month's score uses only data up to that month. Only the latest few months can change, when a late release replaces a stand-in value."],
  ["Normal swings.", "Measured on calm years only: the two years after each known shock are skipped. Otherwise Covid would make the normal range for 2022 several times too wide and hide real falls."],
  ["Late releases.", "A value stands in for up to three months while the next one is due. A month is published only when every category has data."],
  ["Weather.", "Electricity demand is adjusted for temperature and working days. Rooftop solar, which grid data does not include, is one reason demand keeps drifting down."],
  ["Limits.", "The index measures recovery from a sharp fall. Slow, double-dip downturns such as 2008 fit it poorly: there it barely tracks GDP."],
  ["No real fall.", "If no indicator fell further than its normal swing, or the index never dropped below 90, the headline says the economy held steady instead of describing a recovery."],
];

/** Weight test: the index under every weighting in the grid, and the alternatives side by side. */
function WeightTest({ sensitivity, groupNames }) {
  const c = useChartColors();
  const s = sensitivity;
  if (!s?.weightings) return null;
  const data = s.band.map((p) => ({ period: p.period, range: [p.low, p.high], equal: p.equal }));
  const summary = weightSummary(s, groupNames);
  const weights = (w) =>
    Object.entries(w)
      .filter(([, v]) => v > 0)
      .map(([g, v]) => `${groupNames[g] || g} ${Math.round(v * 100)}%`)
      .join(", ");
  return (
    <section className="panel weights-panel" aria-labelledby="weights-title">
      <div className="panel-head">
        <h3 id="weights-title">Do the weights matter?</h3>
      </div>
      <div className="weights-body">
        <div>
          <p className="lede" style={{ marginBottom: 12 }}>{summary.join(" ")}</p>
          <div className="legend" style={{ marginBottom: 4 }}>
            <span><span className="line-key" style={{ color: c.index }} />Equal weights</span>
            <span><span className="key" style={{ background: c["index-soft"], outline: `1px solid ${c.axis}` }} />Range across all {s.weightings} weightings</span>
          </div>
          <ResponsiveContainer width="100%" height={240}>
            <ComposedChart data={data} margin={{ top: 10, right: 12, bottom: 0, left: -16 }}>
              <CartesianGrid stroke={c.grid} vertical={false} />
              <XAxis dataKey="period" ticks={yearTicks(data.map((d) => d.period))} tickFormatter={(p) => p.slice(0, 4)} interval="preserveStartEnd" {...axisProps(c)} />
              <YAxis domain={[0, 110]} ticks={[0, 25, 50, 75, 100]} {...axisProps(c)} axisLine={false} />
              <ReferenceLine y={100} stroke={c["ink-3"]} />
              <Tooltip cursor={{ stroke: c.axis }} content={<ChartTooltip rows={[
                { name: "Equal weights", color: c.index, get: (d) => d.equal, format: (v) => v.toFixed(1) },
                { name: "Highest weighting", color: c.axis, get: (d) => d.range[1], format: (v) => v.toFixed(1) },
                { name: "Lowest weighting", color: c.axis, get: (d) => d.range[0], format: (v) => v.toFixed(1) },
              ]} />} />
              <Area dataKey="range" stroke="none" fill={c["index-soft"]} {...NO_ANIMATION} />
              <Line dataKey="equal" stroke={c.index} strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: c.surface, strokeWidth: 2 }} {...NO_ANIMATION} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
        <table className="weights-table">
          <thead>
            <tr>
              <th scope="col">Weighting</th>
              <th scope="col">Index now</th>
              <th scope="col">Match with GDP</th>
            </tr>
          </thead>
          <tbody>
            {s.schemes.map((sc) => (
              <tr key={sc.label} className={sc.kind === "equal" ? "selected" : ""}>
                <th scope="row">
                  {sc.label}
                  {sc.kind === "best_fit" && <span className="weights-detail">{weights(sc.weights)}</span>}
                </th>
                <td className="num">{sc.latest === null ? "n/a" : Math.round(sc.latest)}</td>
                <td className="num">{formatCorrelation(sc.correlation)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted weights-note">
        Match with GDP is the correlation used in the GDP check. Timing is more sensitive than the end result: when an index
        first touches 100 can move by months under other weights, so the comparison above uses fixed points in time.
      </p>
    </section>
  );
}

/** The GDP check for every preset shock, so one good match is not mistaken for the rule. */
function GdpAcrossShocks({ compare, selectedKey }) {
  const presets = (compare?.shocks || []).filter((s) => s.preset);
  if (!presets.length) return null;
  return (
    <div className="gdp-across">
      <h4>Across the preset shocks</h4>
      <table className="weights-table">
        <thead>
          <tr>
            <th scope="col">Shock</th>
            <th scope="col">Match with GDP</th>
            <th scope="col">Agreement</th>
          </tr>
        </thead>
        <tbody>
          {presets.map((s) => (
            <tr key={s.key} className={s.key === selectedKey ? "selected" : ""}>
              <th scope="row">{s.label}</th>
              <td className="num">{formatCorrelation(s.gdp_correlation)}</td>
              <td className="agreement">{s.gdp_agreement}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Method({ validation, sensitivity, groupNames, status, compare, selectedKey }) {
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
          <p>How much the indicator usually moves in a year, from the three most recent calm years before the shock.</p>
        </li>
        <li>
          <h4>Track the gap</h4>
          <p>Each month: how far below normal it is, and the worst gap so far, using only data available at the time.</p>
        </li>
        <li>
          <h4>Score and combine</h4>
          <p>Indicators are averaged within their category; the four categories count equally. Surveys are kept apart as the Sentiment signal.</p>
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
          <GdpAcrossShocks compare={compare} selectedKey={selectedKey} />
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
      <WeightTest sensitivity={sensitivity} groupNames={groupNames} />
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
