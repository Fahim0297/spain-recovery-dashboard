import { useState } from "react";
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

import { formatPeriod } from "../format.js";
import { useChartColors, useMediaQuery } from "../hooks.js";
import { ChartTooltip, NO_ANIMATION, axisProps } from "./common.jsx";

// Chart geometry, shared with the line-end labels drawn beside the plot
const HEIGHT = 340;
const MARGIN = { top: 16, right: 168, bottom: 4, left: -12 };
const NARROW_MARGIN = { ...MARGIN, right: 12 }; // phones: a legend replaces the end labels
const X_AXIS_HEIGHT = 46;
const Y_MAX = 110;
const PLOT_TOP = MARGIN.top;
const PLOT_HEIGHT = HEIGHT - MARGIN.top - MARGIN.bottom - X_AXIS_HEIGHT;
const LABEL_GAP = 18; // px between stacked line-end labels

const VIEWS = {
  five: { label: "First 5 years", months: 60, tick: 12 },
  all: { label: "All years", months: null, tick: 24 },
};

function yearsLabel(month) {
  if (month % 12 !== 0) return `${month} months after the shock`;
  const years = month / 12;
  return years === 0 ? "The shock month" : `${years} year${years === 1 ? "" : "s"} after the shock`;
}

/**
 * Colour and line style per shock. Only three palette colours stay distinct for every pair
 * of crossing lines (checked with the palette validator), so they go to the shocks that
 * really fell, in order; a shock with no real fall is a grey dashed line and a chosen month
 * a dark solid one. The selected shock is drawn thicker and on top.
 */
function styleShocks(shocks, selectedKey, c) {
  let next = 0;
  return shocks.map((s) => {
    let color = c["ink-3"];
    let dash;
    if (!s.preset) color = c.ink;
    else if (s.steady) dash = "6 4";
    else if (next < 3) color = c[`shock-${++next}`];
    const name = s.preset ? s.label : `${formatPeriod(s.shock)} (chosen month)`;
    return { ...s, name, color, dash, selected: s.key === selectedKey };
  });
}

/** Labels at the right of the plot, one per line, nudged apart so they never overlap. */
function EndLabels({ lines, maxMonth }) {
  const ends = lines
    .map((l) => {
      const visible = l.path.filter((p) => p.value !== null && p.month <= maxMonth);
      const last = visible.at(-1);
      return last ? { ...l, value: last.value, y: PLOT_TOP + ((Y_MAX - Math.min(last.value, Y_MAX)) / Y_MAX) * PLOT_HEIGHT } : null;
    })
    .filter(Boolean)
    .sort((a, b) => a.y - b.y);
  for (let i = 1; i < ends.length; i++) ends[i].y = Math.max(ends[i].y, ends[i - 1].y + LABEL_GAP);
  const overflow = ends.length ? ends.at(-1).y - (PLOT_TOP + PLOT_HEIGHT) : 0;
  if (overflow > 0) ends.forEach((e) => (e.y -= overflow));
  return (
    <div className="end-labels" aria-hidden="true" style={{ width: MARGIN.right - 12 }}>
      {ends.map((e) => (
        <span key={e.key} className={e.selected ? "selected" : ""} style={{ top: e.y - 9 }}>
          <span className="line-key" style={{ color: e.color, borderTopStyle: e.dash ? "dashed" : "solid" }} />
          {e.name}
        </span>
      ))}
    </div>
  );
}

const reading = (v) => (v === null || v === undefined ? "n/a" : Math.round(v));

function gdpBack(s) {
  if (!s.gdp_fell_below) return "Never fell below";
  if (s.gdp_quarters_back === null) return "Not yet";
  return `${s.gdp_quarters_back} quarters`;
}

export function CompareShocks({ compare, selectedKey }) {
  const c = useChartColors();
  const [view, setView] = useState("five");
  const narrow = useMediaQuery("(max-width: 640px)");
  if (!compare?.shocks?.length) return null;
  const lines = styleShocks(compare.shocks, selectedKey, c);
  const longest = Math.max(...lines.map((l) => l.path.at(-1)?.month ?? 0));
  const maxMonth = VIEWS[view].months ?? longest;
  const rows = Array.from({ length: maxMonth + 1 }, (_, month) => ({ month }));
  for (const l of lines) for (const p of l.path) if (p.month <= maxMonth) rows[p.month][l.key] = p.value;
  const ticks = Array.from({ length: Math.floor(maxMonth / VIEWS[view].tick) + 1 }, (_, i) => i * VIEWS[view].tick);
  const ordered = [...lines.filter((l) => !l.selected), ...lines.filter((l) => l.selected)]; // selected on top
  return (
    <section className="section" aria-labelledby="compare-title">
      <h2 id="compare-title">Compare shocks</h2>
      <p className="lede">
        Each recovery measured the same way and lined up by time since its shock. 100 = back to the pre-shock level.
      </p>
      <div className="panel">
        <div className="table-tools">
          <span className="small muted">The shock chosen above is drawn thicker.</span>
          <div role="group" aria-label="Time span" style={{ display: "flex", gap: 6 }}>
            {Object.entries(VIEWS).map(([key, v]) => (
              <button key={key} type="button" className="pill" aria-pressed={view === key} onClick={() => setView(key)}>
                {v.label}
              </button>
            ))}
          </div>
        </div>
        <div className="compare-chart">
          <ResponsiveContainer width="100%" height={HEIGHT}>
            <LineChart data={rows} margin={narrow ? NARROW_MARGIN : MARGIN}>
              <CartesianGrid stroke={c.grid} vertical={false} />
              <XAxis
                dataKey="month"
                type="number"
                domain={[0, maxMonth]}
                ticks={ticks}
                tickFormatter={(m) => `${m / 12}`}
                height={X_AXIS_HEIGHT}
                label={{ value: "Years since the shock", position: "insideBottom", offset: 0, fill: c["ink-2"], fontSize: 12 }}
                {...axisProps(c)}
              />
              <YAxis domain={[0, Y_MAX]} ticks={[0, 25, 50, 75, 100]} {...axisProps(c)} axisLine={false} />
              <ReferenceLine y={100} stroke={c["ink-3"]} />
              <Tooltip
                cursor={{ stroke: c.axis }}
                content={
                  <ChartTooltip
                    labelFormatter={yearsLabel}
                    rows={lines.map((l) => ({ name: l.name, color: l.color, dashed: Boolean(l.dash), get: (d) => d[l.key], format: (v) => v.toFixed(1) }))}
                  />
                }
              />
              {ordered.map((l) => (
                <Line
                  key={l.key}
                  dataKey={l.key}
                  name={l.name}
                  stroke={l.color}
                  strokeWidth={l.selected ? 3 : 1.75}
                  strokeDasharray={l.dash}
                  dot={false}
                  activeDot={{ r: l.selected ? 5 : 3.5, stroke: c.surface, strokeWidth: 2 }}
                  connectNulls={false}
                  {...NO_ANIMATION}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
          {!narrow && <EndLabels lines={lines} maxMonth={maxMonth} />}
        </div>
        {narrow && (
          <div className="legend" style={{ marginTop: 4 }}>
            {lines.map((l) => (
              <span key={l.key}>
                <span className="line-key" style={{ color: l.color, borderTopStyle: l.dash ? "dashed" : "solid" }} />
                {l.name}
              </span>
            ))}
          </div>
        )}
        {view === "all" && (
          <p className="small muted" style={{ marginTop: 8 }}>
            Later shocks show up in older lines too: the sharp drops in the 2012 and 2008 lines, around 8 and 11 years
            in, are Covid.
          </p>
        )}
        <div className="table-scroll">
          <table className="compare-table">
            <caption className="visually-hidden">Recovery Index readings for each shock</caption>
            <thead>
              <tr>
                <th scope="col">Shock</th>
                <th scope="col">After 1 year</th>
                <th scope="col">After 2 years</th>
                <th scope="col">After 5 years</th>
                <th scope="col">Now{lines[0]?.latest_period ? ` (${formatPeriod(lines[0].latest_period)})` : ""}</th>
                <th scope="col">Real GDP back to its pre-shock level</th>
              </tr>
            </thead>
            <tbody>
              {lines.map((l) => (
                <tr key={l.key} className={l.selected ? "selected" : ""} aria-current={l.selected ? "true" : undefined}>
                  <th scope="row">
                    <span className="line-key" style={{ color: l.color, borderTopStyle: l.dash ? "dashed" : "solid" }} />
                    {l.name}
                  </th>
                  {l.steady ? (
                    <td colSpan={3} className="steady-note">No real fall: no indicator left its normal range</td>
                  ) : (
                    <>
                      <td className="num">{reading(l.after_1y)}</td>
                      <td className="num">{reading(l.after_2y)}</td>
                      <td className="num">{reading(l.after_5y)}</td>
                    </>
                  )}
                  <td className="num">{reading(l.latest)}</td>
                  <td>{gdpBack(l)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
