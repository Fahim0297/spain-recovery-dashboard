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

import { CircleAlert } from "lucide-react";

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

const MAX_MONTH = 60; // the first five years after each shock
const FADED = 0.35; // opacity of the shocks not chosen above

function yearsLabel(month) {
  if (month % 12 !== 0) return `${month} months after the shock`;
  const years = month / 12;
  return years === 0 ? "The shock month" : `${years} year${years === 1 ? "" : "s"} after the shock`;
}

/**
 * Colour and line style per shock, fixed so a shock keeps its colour: the default shock gets
 * the first colour (the index blue), the other presets the rest in list order. The four
 * colours were checked with the palette validator so every pair stays distinct, for
 * colour-blind readers too, in light and dark mode. A chosen month is a dark dashed line.
 * The shock chosen above is drawn thicker and on top; the others are faded.
 */
function styleShocks(shocks, selectedKey, c) {
  const slot = {};
  let next = 1;
  for (const s of [...shocks.filter((x) => x.default), ...shocks.filter((x) => x.preset && !x.default)]) {
    if (next <= 4) slot[s.key] = next++;
  }
  return shocks.map((s) => {
    const color = slot[s.key] ? c[`shock-${slot[s.key]}`] : c.ink;
    const dash = s.preset ? undefined : "6 4";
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
          <span className="line-key" style={{ color: e.color, borderTopStyle: e.dash ? "dashed" : "solid", opacity: e.selected ? 1 : FADED + 0.25 }} />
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
  const narrow = useMediaQuery("(max-width: 640px)");
  if (!compare?.shocks?.length) return null;
  const lines = styleShocks(compare.shocks, selectedKey, c);
  const maxMonth = MAX_MONTH;
  const rows = Array.from({ length: maxMonth + 1 }, (_, month) => ({ month }));
  for (const l of lines) for (const p of l.path) if (p.month <= maxMonth) rows[p.month][l.key] = p.value;
  const ticks = [0, 12, 24, 36, 48, 60];
  const ordered = [...lines.filter((l) => !l.selected), ...lines.filter((l) => l.selected)]; // selected on top
  return (
    <section className="section" aria-labelledby="compare-title">
      <h2 id="compare-title">Compare shocks</h2>
      <p className="lede">The first five years of each recovery by time since the shock.</p>
      <p className="lede-note"><CircleAlert size={15} aria-hidden="true" />100 = back to the pre-shock level.</p>
      <div className="panel">
        <p className="small muted" style={{ marginBottom: 8 }}>The shock chosen at the top of the page is highlighted.</p>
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
                  strokeWidth={l.selected ? 3 : 2}
                  strokeOpacity={l.selected ? 1 : FADED}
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
                    <td colSpan={3} className="steady-note">Held steady: no real fall to recover from</td>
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
