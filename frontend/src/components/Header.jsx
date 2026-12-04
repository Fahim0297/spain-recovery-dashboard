import { CheckCircle2, AlertTriangle, RefreshCw } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { relativeTime } from "../format.js";
import { freshnessSummary, lastChecked } from "../insight.js";

export function Header({ status, onRefresh, refreshing, message }) {
  const summary = freshnessSummary(status?.sources);
  const Icon = summary.tone === "ok" ? CheckCircle2 : AlertTriangle;
  const checked = lastChecked(status);
  return (
    <header className="masthead">
      <div className="brand">
        <h1>Spain Economy Recovery Monitor</h1>
        <p>How much of the ground Spain lost in an economic shock has been won back, from live public data.</p>
      </div>
      <div className="data-status" aria-live="polite">
        <span className="sentence">
          <Icon size={16} aria-hidden="true" color={summary.tone === "ok" ? "var(--status-ok)" : "var(--status-warn)"} />
          <span>
            {message || summary.text}
            {checked && !message ? ` Last checked ${relativeTime(checked)}.` : ""}
          </span>
        </span>
        <button className="button" type="button" onClick={onRefresh} disabled={refreshing}>
          <RefreshCw size={14} aria-hidden="true" className={refreshing ? "spin" : ""} />
          {refreshing ? "Checking sources" : "Check for new data"}
        </button>
      </div>
    </header>
  );
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const FALLBACK_RANGE = { earliest: "2003-01", latest: null }; // until the API answers

/**
 * Month and year menus: work the same in every browser (Safari has no month picker). They
 * offer only months with data: from 2003 (enough history for a baseline) to the latest month
 * the index covers, which the API reports and which moves forward as new data arrives.
 */
function MonthPicker({ value, onChange, range = FALLBACK_RANGE }) {
  const now = new Date();
  const latest = range.latest || `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
  const [firstYear, firstMonth] = range.earliest.split("-").map(Number);
  const [lastYear, lastMonth] = latest.split("-").map(Number);
  const [draft, setDraft] = useState({ year: "", month: "" });
  // A finished draft with no value means a preset was chosen since: show empty menus again.
  const finished = draft.year && draft.month;
  const [year, month] = value ? value.split("-") : finished ? ["", ""] : [draft.year, draft.month];
  const years = Array.from({ length: lastYear - firstYear + 1 }, (_, i) => String(lastYear - i));
  const allowed = (y, m) => !(Number(y) === lastYear && m > lastMonth) && !(Number(y) === firstYear && m < firstMonth);

  const update = (next) => {
    const merged = { year, month, ...next };
    setDraft(merged);
    if (merged.year && merged.month) {
      // A month beyond the data in the latest year moves back to the latest month
      const m = Number(merged.year) === lastYear ? Math.min(Number(merged.month), lastMonth) : Number(merged.month);
      onChange(`${merged.year}-${String(m).padStart(2, "0")}`);
    }
  };

  return (
    <span className={`custom-month${value ? " active" : ""}`}>
      Any month
      <select aria-label="Shock month" value={month || ""} onChange={(e) => update({ month: e.target.value })}>
        <option value="" disabled>Month</option>
        {MONTHS.map((name, i) => (
          <option key={name} value={String(i + 1).padStart(2, "0")} disabled={Boolean(year) && !allowed(year, i + 1)}>
            {name}
          </option>
        ))}
      </select>
      <select aria-label="Shock year" value={year || ""} onChange={(e) => update({ year: e.target.value })}>
        <option value="" disabled>Year</option>
        {years.map((y) => <option key={y} value={y}>{y}</option>)}
      </select>
    </span>
  );
}

export function ShockPicker({ shocks, selected, custom, onPreset, onCustom, range }) {
  return (
    <fieldset className="shock-picker">
      <legend>Shock to measure from</legend>
      {(shocks || []).map((s) => (
        <button
          key={s.key}
          type="button"
          className="pill"
          aria-pressed={!custom && (selected ? selected === s.key : s.default)}
          onClick={() => onPreset(s.key)}
        >
          {s.label}
        </button>
      ))}
      <MonthPicker value={custom} onChange={onCustom} range={range || undefined} />
    </fieldset>
  );
}

/**
 * The shock choice stays pinned to the top while scrolling. Once pinned it also shows the
 * dashboard name, which links back to the top.
 */
export function ShockBar(props) {
  const sentinel = useRef(null);
  const [stuck, setStuck] = useState(false);
  useEffect(() => {
    const el = sentinel.current;
    if (!el || !("IntersectionObserver" in window)) return undefined;
    const observer = new IntersectionObserver(([entry]) => setStuck(!entry.isIntersecting));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  return (
    <>
      <div ref={sentinel} className="shock-sentinel" aria-hidden="true" />
      <div className={`shock-bar${stuck ? " stuck" : ""}`}>
        <a className="shock-bar-title" href="#top" tabIndex={stuck ? 0 : -1} aria-hidden={!stuck}>
          Spain Economy Recovery Monitor
        </a>
        <ShockPicker {...props} />
      </div>
    </>
  );
}
