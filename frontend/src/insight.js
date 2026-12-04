// Turns API results into the sentences and groupings the dashboard shows.

import { formatCorrelation, formatPeriod } from "./format.js";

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

const NAME_LOW_AFTER_MONTHS = 3; // for a chosen month, a low further away than this is named
const PRICE_SPIKE_POINTS = 3; // inflation this far above its pre-shock average is a price shock
const PRICE_WINDOW_MONTHS = 24; // only a rise within two years of the shock counts

function monthsBetween(from, to) {
  const [y1, m1] = from.split("-").map(Number);
  const [y2, m2] = to.split("-").map(Number);
  return (y2 - y1) * 12 + (m2 - m1);
}

function howLong(months) {
  return months < 24 ? `${months} months` : `about ${Math.round(months / 12)} years`;
}

/**
 * Inflation's peak in the two years after the shock, if it rose well above its own pre-shock
 * average: the sign of a price shock rather than an output shock (as in 2022).
 */
export function priceSpike(context, window) {
  const inflation = context?.find((i) => i.id === "inflation");
  const points = (inflation?.series || []).filter((p) => p.value !== null);
  const before = points.filter((p) => p.period >= window.baseline_start && p.period <= window.baseline_end);
  const after = points.filter((p) => p.period >= window.shock && monthsBetween(window.shock, p.period) < PRICE_WINDOW_MONTHS);
  if (!before.length || !after.length) return null;
  const base = before.reduce((sum, p) => sum + p.value, 0) / before.length;
  const peak = after.reduce((a, b) => (b.value > a.value ? b : a));
  return peak.value - base >= PRICE_SPIKE_POINTS ? { ...peak, base } : null;
}

/**
 * The headline and the line under it, written from the data. Three situations:
 * nothing fell beyond normal swings (no ground was lost), a chosen month whose deepest fall
 * came well after it (usually a later shock), and an ordinary recovery from a fall.
 */
export function headline(recovery, context) {
  const h = recovery?.headline;
  const w = recovery?.window;
  const shock = shockName(w);
  if (!h) {
    return { title: `There is not enough data to score ${shock} yet.`, detail: "" };
  }
  const custom = w?.key === "custom";
  const since = custom ? formatPeriod(w.shock) : null;

  // Held steady (decided by the backend): nothing fell beyond its normal range, or the index
  // as a whole never dropped below 90
  if (h.steady) {
    const title = custom
      ? `Spain's economy held steady after ${since}.`
      : `Spain's hard data held up through ${shock}.`;
    const fell = (recovery.indicators || []).filter((i) => i.role === "index" && i.fell_beyond_normal).map((i) => i.name.toLowerCase());
    let detail;
    if (!fell.length) {
      detail = "No indicator worsened by more than its normal year-to-year swing, so there was no lost ground to win back.";
    } else {
      const range = fell.length === 1 ? "its normal range" : "their normal ranges";
      detail = `${capitalise(listNames(fell))} moved outside ${range}, but the index never dropped below ${Math.round(h.worst_value)}, so overall little ground was lost.`;
    }
    const spike = priceSpike(context, w);
    if (spike) {
      detail += ` The hit showed up in prices instead: inflation peaked at ${spike.value.toFixed(1)}% in ${formatPeriod(spike.period)}, up from ${spike.base.toFixed(1)}% before.`;
    }
    return { title, detail, steady: true };
  }

  const value = Math.round(h.value);
  const gap = custom ? monthsBetween(w.shock, h.worst_period) : 0;
  let title;
  let note = "";
  if (gap > NAME_LOW_AFTER_MONTHS) {
    const fall = `its deepest fall since ${since}`;
    if (value >= 100) title = `Spain has won back all the ground lost in ${fall}.`;
    else if (value <= 5) title = `Spain is still close to ${fall}.`;
    else title = `Spain has won back ${value}% of the ground lost in ${fall}.`;
    note = `That low came in ${formatPeriod(h.worst_period)}, ${howLong(gap)} after the month chosen. To measure a shock from its start, pick the month it began. `;
  } else if (value >= 100) title = `Spain has won back all the ground it lost in ${shock}.`;
  else if (value <= 5) title = `Spain is still close to its lowest point since ${shock}.`;
  else title = `Spain has won back ${value}% of the ground it lost in ${shock}.`;

  const behind = lagging(recovery.indicators).map((i) => i.name.toLowerCase());
  const one = custom ? `its level before ${since}` : "its pre-shock level";
  const many = custom ? `their levels before ${since}` : "their pre-shock levels";
  let detail;
  // "behind", not "below": for unemployment, being behind means being higher
  if (behind.length === 0) detail = `Every indicator is back near ${custom ? `its level before ${since}` : "its pre-shock level"} or better.`;
  else if (behind.length === 1) detail = `${capitalise(behind[0])} is still behind ${one}.`;
  else detail = `${capitalise(listNames(behind))} are still behind ${many}.`;
  return { title, detail: note + detail, steady: false };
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

const FIT_GAIN_WORTH_NOTING = 0.02; // a smaller gain in GDP correlation counts as "barely"
const WEAK_MATCH = 0.5; // below this, no weighting tracks GDP

const pct = (w) => `${Math.round(w * 100)}%`;
const fixed2 = (v) => (v < 0 ? `−${Math.abs(v).toFixed(2)}` : v.toFixed(2));

/** Plain sentences for the weight test: the range, whether the verdict holds, and the GDP fit. */
export function weightSummary(s, groupNames = {}) {
  if (!s?.weightings) return [];
  const lo = Math.round(s.latest_low);
  const hi = Math.round(s.latest_high);
  const sentences = [
    `Across all ${s.weightings} weightings with each category between ${pct(s.min_weight)} and ${pct(s.max_weight)}, the index for ${formatPeriod(s.latest_period)} ranges from ${lo} to ${hi} (equal weights: ${Math.round(s.latest_equal)}).`,
  ];
  if (s.latest_low >= 100) sentences.push("Every one of them puts Spain at or above its pre-shock level.");
  else if (s.latest_high < 100) sentences.push("Every one of them puts Spain still short of its pre-shock level.");
  else sentences.push("Whether Spain is back above its pre-shock level depends on the weights.");

  const equal = s.schemes.find((x) => x.kind === "equal");
  const best = s.schemes.find((x) => x.kind === "best_fit");
  if (!best || equal?.correlation === null || equal?.correlation === undefined) {
    sentences.push("GDP did not really fall after this shock, so there is no GDP match to tune.");
  } else if (best.correlation < WEAK_MATCH) {
    sentences.push(`No weighting tracks GDP for this shock (best ${fixed2(best.correlation)}), so the weak match comes from the method, not the weights.`);
  } else if (best.correlation - equal.correlation < FIT_GAIN_WORTH_NOTING) {
    sentences.push("Weights tuned to track GDP barely improve the match, so equal weights stay.");
  } else {
    const [category, weight] = Object.entries(best.weights).reduce((a, b) => (b[1] > a[1] ? b : a));
    sentences.push(
      `Weights tuned to GDP raise the match from ${fixed2(equal.correlation)} to ${fixed2(best.correlation)}, but only by putting ${pct(weight)} on ${groupNames[category] || category}, which is unlikely to hold for the next shock.`,
    );
  }
  return sentences;
}

const EARLY_READ_MONTHS = 6; // fewer scored months than this is an early read
const OVERLAP_MONTHS = 24; // a shock's turbulent stretch, as in the backend

/** A caution when only a few months have been scored since the shock. */
export function earlyRead(recovery) {
  const months = recovery?.index?.length ?? 0;
  const h = recovery?.headline;
  if (!h || months >= EARLY_READ_MONTHS) return null;
  const span = months === 1 ? "1 month" : `${months} months`;
  return `Early read: only ${span} of data so far, from ${h.indicators_used} of ${h.indicators_total} indicators. The picture can change as more data arrives.`;
}

/**
 * A caution when the chosen shock starts within two years after another known shock: its
 * pre-shock year then sits inside that shock or its rebound, so it was not a normal year.
 */
export function overlapNote(window, shocks) {
  if (!window?.shock || !shocks?.length) return null;
  const earlier = shocks
    .filter((s) => s.key !== window.key)
    .map((s) => ({ ...s, gap: monthsBetween(s.shock, window.shock) }))
    .filter((s) => s.gap > 0 && s.gap <= OVERLAP_MONTHS)
    .sort((a, b) => a.gap - b.gap)[0];
  if (!earlier) return null;
  return `The year before ${formatPeriod(window.shock)} overlaps ${shockName(earlier)} or the two years after it, so it was not a normal year to measure against. Read the results with care.`;
}
