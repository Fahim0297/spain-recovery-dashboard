// Formatting helpers: periods, values and changes, written the way a reader expects them.

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const MINUS = "−"; // a true minus sign, not a hyphen

/** "2026-10" -> "Oct 2026", "2026Q3" -> "Q3 2026", "2026-11-26" -> "26 Nov 2026". */
export function formatPeriod(period) {
  if (!period) return "n/a";
  const quarter = /^(\d{4})Q([1-4])$/.exec(period);
  if (quarter) return `Q${quarter[2]} ${quarter[1]}`;
  const day = /^(\d{4})-(\d{2})-(\d{2})$/.exec(period);
  if (day) return `${Number(day[3])} ${MONTHS[Number(day[2]) - 1]} ${day[1]}`;
  const month = /^(\d{4})-(\d{2})$/.exec(period);
  if (month) return `${MONTHS[Number(month[2]) - 1]} ${month[1]}`;
  return period;
}

/** Short axis label: the year for January, otherwise nothing. */
export function yearTick(period) {
  return period && period.endsWith("-01") ? period.slice(0, 4) : "";
}

/** +5.5 / −3.7 with a real minus sign. */
export function signed(value, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(value)) return "n/a";
  const rounded = Number(value.toFixed(digits));
  if (rounded === 0) return (0).toFixed(digits);
  return `${rounded > 0 ? "+" : MINUS}${Math.abs(rounded).toFixed(digits)}`;
}

/** A change: "+5.5%", "−3.7 pts", or "+12 bp" for series measured in basis points. */
export function formatChange(value, compareAs, unit = "") {
  if (value === null || value === undefined) return "n/a";
  if (unit.toLowerCase() === "basis points") return `${signed(value, 0)} bp`;
  return compareAs === "points" ? `${signed(value)} pts` : `${signed(value)}%`;
}

function grouped(value, digits = 0) {
  return value.toLocaleString("en-GB", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

/** A published value with its unit, in plain English. */
export function formatValue(value, unit = "") {
  if (value === null || value === undefined) return "n/a";
  const u = unit.toLowerCase();
  const negative = value < 0 ? MINUS : "";
  const abs = Math.abs(value);
  if (u.startsWith("%")) return `${negative}${abs.toFixed(1)}%`;
  if (u === "gwh") return `${grouped(value)} GWh`;
  if (u === "basis points") return `${negative}${abs.toFixed(0)} bp`;
  if (u.startsWith("eur million")) {
    return abs >= 1000 ? `€${grouped(value / 1000, 1)} billion` : `€${grouped(value)} million`;
  }
  if (u === "nights" || u === "tourists") {
    return abs >= 1e6 ? `${grouped(value / 1e6, 1)} million` : grouped(value);
  }
  if (u.startsWith("eur million, 2010")) return `€${grouped(value / 1000, 1)} billion`;
  return `${negative}${grouped(abs, 1)}`;
}

/** "just now", "12 min ago", "3 hours ago", "2 days ago". */
export function relativeTime(iso, now = new Date()) {
  if (!iso) return "never";
  const seconds = Math.max(0, (now.getTime() - new Date(iso).getTime()) / 1000);
  if (seconds < 60) return "just now";
  if (seconds < 3600) return `${Math.round(seconds / 60)} min ago`;
  const hours = Math.round(seconds / 3600);
  if (hours < 48) return `${hours} hour${hours === 1 ? "" : "s"} ago`;
  return `${Math.round(hours / 24)} days ago`;
}

/** Short axis label: "10%", "€15bn", "12m", "−5". */
export function axisValue(value, unit = "") {
  const u = unit.toLowerCase();
  const sign = value < 0 ? MINUS : "";
  const abs = Math.abs(value);
  const trim = (x) => String(Number(x.toFixed(1)));
  if (abs === 0) return u.startsWith("%") ? "0%" : "0";
  if (u.startsWith("%")) return `${sign}${trim(abs)}%`;
  if (u.startsWith("eur million")) return `${sign}€${trim(abs / 1000)}bn`;
  if (u === "nights" || u === "tourists") return `${sign}${trim(abs / 1e6)}m`;
  if (abs >= 10000) return `${sign}${trim(abs / 1000)}k`;
  return `${sign}${trim(abs)}`;
}

/**
 * A y-axis that fits the data with round ticks (steps of 1, 2, 2.5 or 5 times a power of ten).
 * Returns the domain to plot and the ticks inside it.
 */
export function axisScale(values, { count = 5, includeZero = false } = {}) {
  const finite = values.filter((v) => Number.isFinite(v));
  if (!finite.length) return { domain: [0, 1], ticks: [0, 1] };
  let min = Math.min(...finite);
  let max = Math.max(...finite);
  if (includeZero) {
    min = Math.min(min, 0);
    max = Math.max(max, 0);
  }
  if (min === max) {
    min -= 1;
    max += 1;
  }
  const pad = (max - min) * 0.06;
  const lo = min >= 0 && min - pad < 0 ? 0 : min - pad;
  const hi = max + pad;
  const raw = (max - min) / (count - 1);
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((s) => s >= raw * 0.999);
  const ticks = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) ticks.push(Number(v.toPrecision(12)));
  return { domain: [lo, hi], ticks };
}

/** A correlation to two decimals, with a true minus sign and never "−0.00". */
export function formatCorrelation(value) {
  if (value === null || value === undefined) return "n/a";
  if (Math.abs(value) < 0.005) return "0.00";
  return value < 0 ? `${MINUS}${Math.abs(value).toFixed(2)}` : value.toFixed(2);
}
