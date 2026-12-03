// Turns API results into the sentences and groupings the dashboard shows.

export const LAGGING_BELOW = 90; // an indicator scoring under 90 has not won back its ground

/** "the 2020 Covid-19 shock" or "the shock that began in Apr 2025". */
export function shockName(window) {
  if (!window) return "the shock";
  if (window.key === "custom") {
    const [year, month] = window.shock.split("-");
    const name = new Date(Number(year), Number(month) - 1).toLocaleString("en-GB", { month: "short" });
    return `the shock that began in ${name} ${year}`;
  }
  // "2022 energy shock" and "2012 euro crisis" already name themselves; "2020 Covid-19" needs the noun.
  return /\b(shock|crisis)$/i.test(window.label) ? `the ${window.label}` : `the ${window.label} shock`;
}

/** Index indicators that are still well short of their pre-shock level, weakest first. */
export function lagging(indicators, threshold = LAGGING_BELOW) {
  return indicators
    .filter((i) => i.role === "index" && i.available && i.latest_score !== null)
    .filter((i) => i.latest_score < threshold)
    .sort((a, b) => a.latest_score - b.latest_score);
}

function listNames(names) {
  if (names.length <= 1) return names.join("");
  return `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
}

/** The headline sentence and the line under it, written from the data. */
export function headline(recovery) {
  const h = recovery?.headline;
  const shock = shockName(recovery?.window);
  if (!h) {
    return { title: `There is not enough data to score ${shock} yet.`, detail: "" };
  }
  const value = Math.round(h.value);
  let title;
  if (value >= 100) title = `Spain has won back all the ground it lost in ${shock}.`;
  else if (value <= 5) title = `Spain is still close to its lowest point since ${shock}.`;
  else title = `Spain has won back ${value}% of the ground it lost in ${shock}.`;

  const behind = lagging(recovery.indicators).map((i) => i.name.toLowerCase());
  let detail;
  if (behind.length === 0) detail = "Every indicator is back near or above its pre-shock level.";
  else if (behind.length === 1) detail = `${capitalise(behind[0])} is still behind its pre-shock level.`;
  else detail = `${capitalise(listNames(behind))} are still behind their pre-shock levels.`;
  return { title, detail };
}

function capitalise(text) {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** True when a change is an improvement, given which direction is good. */
export function isBetter(change, higherIsBetter) {
  if (change === null || change === undefined || change === 0) return null;
  return higherIsBetter ? change > 0 : change < 0;
}

/** One plain sentence about data freshness across all series. */
export function freshnessSummary(sources = []) {
  const count = (status) => sources.filter((s) => s.freshness.status === status).length;
  const stale = count("stale");
  const late = count("late");
  const missing = count("missing");
  const total = sources.length;
  if (!total) return { tone: "warn", text: "Checking the data." };
  if (!stale && !late && !missing) return { tone: "ok", text: `All ${total} data series are up to date.` };
  const parts = [];
  if (stale) parts.push(`${stale} showing saved data because the source did not respond`);
  if (late) parts.push(`${late} waiting for an overdue release`);
  if (missing) parts.push(`${missing} without data`);
  return { tone: "warn", text: `${total - stale - late - missing} of ${total} data series are up to date; ${parts.join(", ")}.` };
}

/** When the data was last fetched: the last full refresh, or else the newest successful fetch. */
export function lastChecked(status) {
  if (status?.last_refresh) return status.last_refresh;
  const times = (status?.sources || []).map((s) => s.freshness.last_success).filter(Boolean).sort();
  return times.at(-1) || null;
}
