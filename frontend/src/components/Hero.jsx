import { CircleAlert } from "lucide-react";

import { formatCorrelation, formatPeriod, signed } from "../format.js";
import { earlyRead, headline, overlapNote } from "../insight.js";
import { HelpLink } from "./common.jsx";

const SCALE_MAX = 110; // scores are capped at 110
const pct = (value) => `${(Math.max(0, Math.min(value, SCALE_MAX)) / SCALE_MAX) * 100}%`;

/**
 * Ground recovered: one row for the index and one per category, all on the same 0-110 scale.
 * Separate rows mean markers never collide, however close the scores are.
 */
function GroundRecovered({ recovery, steady }) {
  const h = recovery.headline;
  const rows = [
    { id: "index", name: "Recovery Index", value: h.value, main: true },
    ...recovery.groups.map((g) => ({ id: g.id, name: g.name, value: g.latest })),
  ];
  const low = steady ? "Lowest point" : "Worst point";
  return (
    <div className="ground" style={{ "--rows": rows.length }}>
      <p className="visually-hidden">{describe(recovery)}</p>
      <div className="ground-guides" aria-hidden="true">
        <span className="guide" style={{ left: 0 }} />
        <span className="guide target" style={{ left: pct(100) }} />
        <span className="guide-label" style={{ left: 0 }}>
          {low} ({formatPeriod(h.worst_period)})
        </span>
        <span className="guide-label target" style={{ left: pct(100) }}>
          Pre-shock level
        </span>
      </div>
      {rows.map((row, n) => (
        <div className={`ground-row${row.main ? " main" : ""}`} key={row.id} style={{ gridRow: n + 2 }}>
          <span className="ground-name">
            <span aria-hidden="true">{row.name}</span>
            {row.main && <HelpLink />}
          </span>
          <span className="ground-track" aria-hidden="true">
            {row.value !== null && (
              <>
                <span className="stem" style={{ width: pct(row.value), background: `var(--${row.id})` }} />
                <span className="pin" style={{ left: pct(row.value), background: `var(--${row.id})` }} />
              </>
            )}
          </span>
          <span className="ground-value num" aria-hidden="true">
            {row.value === null ? "n/a" : Math.round(row.value)}
          </span>
        </div>
      ))}
      <p className="ground-caption" aria-hidden="true">
        0 = {low.toLowerCase()} ({formatPeriod(h.worst_period)}), dashed line = pre-shock level (100).
      </p>
    </div>
  );
}

function describe(recovery) {
  const groups = recovery.groups
    .filter((g) => g.latest !== null)
    .map((g) => `${g.name} ${Math.round(g.latest)}`)
    .join(", ");
  return `Recovery Index ${Math.round(recovery.headline.value)} on a scale where 0 is the lowest point and 100 the pre-shock level. By category: ${groups}.`;
}

const DIRECTION = { up: "rising", down: "falling", flat: "holding steady" };

/**
 * Keeps hyphenated words ("pre-shock", "year-to-year") and a phrase such as "2020 Covid-19"
 * on one line, so text never breaks at a hyphen.
 */
function keepTogether(text, phrase = "") {
  const escaped = phrase.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const pattern = new RegExp(`(${escaped ? `${escaped}|` : ""}\\S+-\\S+)`, "g");
  return text.split(pattern).map((part, i) =>
    i % 2 === 1 ? <span key={i} style={{ whiteSpace: "nowrap" }}>{part}</span> : part,
  );
}

/**
 * Headline and its explanation on the left, the ground-recovered graphic fixed at the top
 * right, and the key figures in one row underneath, so nothing shifts with the text length.
 */
export function Hero({ recovery, context, shocks }) {
  const text = headline(recovery, context);
  const notes = [earlyRead(recovery), overlapNote(recovery.window, shocks)].filter(Boolean);
  const h = recovery.headline;
  const m = h?.momentum;
  const v = recovery.validation;
  const s = recovery.sentiment;
  return (
    <section className="hero" aria-labelledby="headline">
      <div className="hero-text">
        <h2 id="headline">{keepTogether(text.title, recovery.window?.label)}</h2>
        {text.detail && <p className="hero-detail">{keepTogether(text.detail)}</p>}
        {notes.map((note) => (
          <p className="hero-note" key={note}>
            <CircleAlert size={16} aria-hidden="true" />
            <span>{note}</span>
          </p>
        ))}
      </div>
      {h && <GroundRecovered recovery={recovery} steady={text.steady} />}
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
                <span className="note">Employers' hiring plans and consumer confidence, scored the same way as the index.</span>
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
                  {v.correlation !== null ? ` Match with the index: ${formatCorrelation(v.correlation)} (${v.strength}).` : ""}
                </span>
              </dd>
            </div>
          )}
        </dl>
      )}
    </section>
  );
}
