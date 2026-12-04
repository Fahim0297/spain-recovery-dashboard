import { formatPeriod, signed } from "../format.js";
import { headline } from "../insight.js";

const SCALE_MAX = 110; // scores are capped at 110
const pct = (value) => `${(Math.max(0, Math.min(value, SCALE_MAX)) / SCALE_MAX) * 100}%`;

/**
 * Ground recovered: one row for the index and one per area, all on the same 0-110 scale.
 * Separate rows mean markers never collide, however close the scores are.
 */
function GroundRecovered({ recovery, steady }) {
  const h = recovery.headline;
  const rows = [
    { id: "index", name: "Recovery Index", value: h.value, main: true },
    ...recovery.groups.map((g) => ({ id: g.id, name: g.name, value: g.latest })),
  ];
  return (
    <div
      className="ground"
      role="img"
      aria-label={describe(recovery)}
      style={{ "--rows": rows.length }}
    >
      <div className="ground-guides" aria-hidden="true">
        <span className="guide" style={{ left: 0 }} />
        <span className="guide target" style={{ left: pct(100) }} />
        <span className="guide-label" style={{ left: 0 }}>
          {steady ? "Lowest point" : "Worst point"} ({formatPeriod(h.worst_period)})
        </span>
        <span className="guide-label target" style={{ left: pct(100) }}>
          Pre-shock level
        </span>
      </div>
      {rows.map((row, n) => (
        <div className={`ground-row${row.main ? " main" : ""}`} key={row.id} style={{ gridRow: n + 2 }} aria-hidden="true">
          <span className="ground-name">{row.name}</span>
          <span className="ground-track">
            {row.value !== null && (
              <>
                <span className="stem" style={{ width: pct(row.value), background: `var(--${row.id})` }} />
                <span className="pin" style={{ left: pct(row.value), background: `var(--${row.id})` }} />
              </>
            )}
          </span>
          <span className="ground-value num">{row.value === null ? "n/a" : Math.round(row.value)}</span>
        </div>
      ))}
      <p className="ground-caption" aria-hidden="true">
        0 = {steady ? "lowest" : "worst"} point ({formatPeriod(h.worst_period)}), dashed line = pre-shock level (100).
      </p>
    </div>
  );
}

function describe(recovery) {
  const groups = recovery.groups
    .filter((g) => g.latest !== null)
    .map((g) => `${g.name} ${Math.round(g.latest)}`)
    .join(", ");
  return `Recovery Index ${Math.round(recovery.headline.value)} on a scale where 0 is the worst point and 100 the pre-shock level. By area: ${groups}.`;
}

const DIRECTION = { up: "rising", down: "falling", flat: "holding steady" };

/** Keeps a phrase such as "2020 Covid-19" on one line, so the headline never breaks at its hyphen. */
function keepTogether(text, phrase) {
  const at = phrase ? text.indexOf(phrase) : -1;
  if (at < 0) return text;
  return (
    <>
      {text.slice(0, at)}
      <span style={{ whiteSpace: "nowrap" }}>{phrase}</span>
      {text.slice(at + phrase.length)}
    </>
  );
}

export function Hero({ recovery, context }) {
  const text = headline(recovery, context);
  const h = recovery.headline;
  const m = h?.momentum;
  const v = recovery.validation;
  const s = recovery.sentiment;
  return (
    <section className="hero" aria-labelledby="headline">
      <div>
        <h2 id="headline">{keepTogether(text.title, recovery.window?.label)}</h2>
        {text.detail && <p className="detail">{text.detail}</p>}
        {h && <GroundRecovered recovery={recovery} steady={text.steady} />}
      </div>
      {h && (
        <dl className="facts">
          <div>
            <dt>Recovery Index, {formatPeriod(h.period)}</dt>
            <dd>
              <span className="value num">{h.value.toFixed(1)}</span>
              <span className="note">
                From {h.indicators_used} of {h.indicators_total} hard-data indicators. 100 means back to the pre-shock level.
              </span>
            </dd>
          </div>
          {m && (
            <div>
              <dt>Pace over the last {m.months} months</dt>
              <dd>
                <span className="value num">{signed(m.change)} points</span>
                <span className="note">Direction: {DIRECTION[m.direction]}</span>
              </dd>
            </div>
          )}
          {s?.value !== null && s?.value !== undefined && (
            <div>
              <dt>Sentiment signal, {formatPeriod(s.period)}</dt>
              <dd>
                <span className="value num">{Math.round(s.value)}</span>
                <span className="note">
                  Employers' hiring plans and consumer confidence, scored the same way as the index. Surveys show how people
                  feel and often turn before hard data, so they are kept apart as an early signal rather than mixed in.
                </span>
              </dd>
            </div>
          )}
          {v?.gdp_change !== null && v?.gdp_change !== undefined && (
            <div>
              <dt>Real GDP, {formatPeriod(v.gdp_period)}</dt>
              <dd>
                <span className="value num">{signed(v.gdp_change)}%</span>
                <span className="note">
                  Against its pre-shock level.
                  {v.correlation !== null ? ` Moves with the index: correlation ${v.correlation.toFixed(2)}.` : ""}
                </span>
              </dd>
            </div>
          )}
        </dl>
      )}
    </section>
  );
}
