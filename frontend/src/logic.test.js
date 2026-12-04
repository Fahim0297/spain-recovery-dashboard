// Run with: npm test (Node's built-in test runner, no extra dependencies).
import assert from "node:assert/strict";
import { test } from "node:test";

import { axisScale, axisValue, formatChange, formatPeriod, formatValue, relativeTime, signed, yearTick } from "./format.js";
import { earlyRead, freshnessSummary, headline, isBetter, lagging, lastChecked, overlapNote, priceSpike, shockName, weightSummary } from "./insight.js";

test("periods read naturally", () => {
  assert.equal(formatPeriod("2026-10"), "Oct 2026");
  assert.equal(formatPeriod("2026Q3"), "Q3 2026");
  assert.equal(formatPeriod("2026-11-26"), "26 Nov 2026");
  assert.equal(formatPeriod(null), "n/a");
  assert.equal(yearTick("2021-01"), "2021");
  assert.equal(yearTick("2021-02"), "");
});

test("signed numbers use a real minus sign and never show -0.0", () => {
  assert.equal(signed(5.46), "+5.5");
  assert.equal(signed(-3.72), "−3.7");
  assert.equal(signed(-0.01), "0.0");
  assert.equal(formatChange(-3.72, "points"), "−3.7 pts");
  assert.equal(formatChange(14.5, "percent"), "+14.5%");
});

test("values carry their units", () => {
  assert.equal(formatValue(10.3, "% of labour force"), "10.3%");
  assert.equal(formatValue(34770000, "nights"), "34.8 million");
  assert.equal(formatValue(19871.4, "GWh"), "19,871 GWh");
  assert.equal(formatValue(12345, "EUR million (not adjusted for inflation)"), "€12.3 billion");
  assert.equal(formatValue(65.2, "basis points"), "65 bp");
  assert.equal(formatValue(-1.1, "balance (% positive minus % negative)"), "−1.1");
});

test("relative times", () => {
  const now = new Date("2026-12-02T12:00:00Z");
  assert.equal(relativeTime("2026-12-02T11:59:30Z", now), "just now");
  assert.equal(relativeTime("2026-12-02T09:00:00Z", now), "3 hours ago");
  assert.equal(relativeTime("2026-11-29T12:00:00Z", now), "3 days ago");
});

const indicators = [
  { id: "exports", name: "Exports volume", role: "index", available: true, latest_score: 86 },
  { id: "elec", name: "Electricity demand", role: "index", available: true, latest_score: 80 },
  { id: "retail", name: "Retail sales volume", role: "index", available: true, latest_score: 110 },
  { id: "conf", name: "Consumer confidence", role: "sentiment", available: true, latest_score: 40 },
];

test("lagging indicators are index indicators under 90, weakest first", () => {
  assert.deepEqual(lagging(indicators).map((i) => i.id), ["elec", "exports"]);
});

test("headline after a real fall", () => {
  const recovery = {
    window: { key: "covid_2020", label: "2020 Covid-19", shock: "2020-03" },
    headline: { value: 105.2, worst_period: "2020-04", indicators_fell: 7, steady: false },
    indicators,
  };
  const h = headline(recovery);
  assert.equal(h.title, "Spain has won back all the ground it lost in the 2020 Covid-19 shock.");
  assert.equal(h.detail, "Electricity demand and exports volume are still behind their pre-shock levels.");
  assert.match(headline({ ...recovery, headline: { ...recovery.headline, value: 61.4 } }).title, /won back 61% of the ground/);
});

test("headline when nothing fell beyond normal swings", () => {
  const quiet = {
    window: { key: "custom", label: "Shock from Apr 2025", shock: "2025-04" },
    headline: { value: 106.9, worst_value: 100.8, worst_period: "2025-08", indicators_fell: 0, steady: true },
    indicators,
  };
  const h = headline(quiet);
  assert.equal(h.title, "Spain's economy held steady after Apr 2025.");
  assert.match(h.detail, /^No indicator worsened by more than its normal year-to-year swing/);
  assert.equal(h.steady, true);
  // One indicator edged past its range but the index never dipped: still held steady, said plainly
  const edged = headline({ ...quiet, headline: { ...quiet.headline, indicators_fell: 1 }, indicators: [{ id: "x", name: "Exports volume", role: "index", fell_beyond_normal: true }] });
  assert.equal(edged.detail, "Exports volume moved outside its normal range, but the index never dropped below 101, so overall little ground was lost.");
  // A preset with no real fall, where prices took the hit
  const energy = { ...quiet, window: { key: "energy_2022", label: "2022 energy shock", shock: "2022-03", baseline_start: "2021-03", baseline_end: "2022-02" } };
  const context = [{ id: "inflation", target: 2, series: [{ period: "2021-06", value: 2.5 }, { period: "2021-12", value: 6.5 }, { period: "2022-07", value: 10.8 }, { period: "2023-01", value: 5.9 }] }];
  const e = headline(energy, context);
  assert.equal(e.title, "Spain's hard data held up through the 2022 energy shock.");
  assert.match(e.detail, /showed up in prices instead: inflation peaked at 10\.8% in Jul 2022, up from 4\.5% before\.$/);
  // A modest rise, or one long after the chosen month, is not a price shock
  const w = { shock: "2025-04", baseline_start: "2024-04", baseline_end: "2025-03" };
  const mild = [{ id: "inflation", series: [{ period: "2024-10", value: 2.8 }, { period: "2026-09", value: 4.9 }, { period: "2027-09", value: 9 }] }];
  assert.equal(priceSpike(mild, w), null);
});

test("headline names a low that came long after the chosen month", () => {
  const early = {
    window: { key: "custom", label: "Shock from Jan 2016", shock: "2016-01" },
    headline: { value: 107, worst_period: "2020-04", indicators_fell: 5, steady: false },
    indicators,
  };
  const h = headline(early);
  assert.equal(h.title, "Spain has won back all the ground lost in its deepest fall since Jan 2016.");
  assert.match(h.detail, /^That low came in Apr 2020, about 4 years after the month chosen\./);
  assert.match(h.detail, /still behind their levels before Jan 2016\.$/);
  // A low soon after the chosen month is just a normal recovery
  const soon = { ...early, window: { ...early.window, shock: "2020-03" }, headline: { ...early.headline, worst_period: "2020-04" } };
  assert.equal(headline(soon).title, "Spain has won back all the ground it lost in the shock that began in Mar 2020.");
});

test("custom shock names", () => {
  assert.equal(shockName({ key: "custom", label: "x", shock: "2025-04" }), "the shock that began in Apr 2025");
  assert.equal(shockName({ key: "gfc_2008", label: "2008 financial crisis" }), "the 2008 financial crisis");
  assert.equal(shockName({ key: "energy_2022", label: "2022 energy shock" }), "the 2022 energy shock");
});

test("axes use round ticks inside a domain that fits the data", () => {
  assert.deepEqual(axisScale([-0.9, 10.8]).ticks, [0, 5, 10]); // inflation
  assert.deepEqual(axisScale([0, 12256087]).ticks, [0, 5e6, 10e6]); // tourists
  assert.deepEqual(axisScale([43, 127.4]).ticks, [50, 75, 100, 125]); // bond spread
  assert.equal(axisScale([0, 12256087]).domain[0], 0); // never padded below zero
  assert.deepEqual(axisScale([-11, 11], { includeZero: true }).ticks, [-10, 0, 10]);
});

test("axis labels are short", () => {
  assert.equal(axisValue(10e6, "tourists"), "10m");
  assert.equal(axisValue(15000, "EUR million (not adjusted for inflation)"), "€15bn");
  assert.equal(axisValue(-5, "%"), "−5%");
  assert.equal(axisValue(0, "basis points"), "0");
  assert.equal(formatChange(12.000000000000007, "points", "basis points"), "+12 bp");
});

test("better or worse depends on which direction is good", () => {
  assert.equal(isBetter(-3.7, false), true); // unemployment fell
  assert.equal(isBetter(-5.5, true), false); // exports fell
  assert.equal(isBetter(0, true), null);
});

test("freshness summary", () => {
  const ok = { freshness: { status: "ok" } };
  assert.equal(freshnessSummary([ok, ok]).text, "All 2 data series are up to date.");
  const s = freshnessSummary([ok, { freshness: { status: "stale" } }]);
  assert.equal(s.tone, "warn");
  assert.match(s.text, /1 of 2 data series are up to date; 1 showing saved data/);
  const status = { last_refresh: null, sources: [{ freshness: { last_success: "2026-12-01T10:00:00Z" } }, { freshness: { last_success: "2026-12-02T09:00:00Z" } }] };
  assert.equal(lastChecked(status), "2026-12-02T09:00:00Z");
});

test("weight test summary", () => {
  const base = { weightings: 231, min_weight: 0.1, max_weight: 0.4, latest_period: "2026-10" };
  const scheme = (kind, correlation, weights = {}) => ({ kind, correlation, weights });
  const covid = weightSummary({ ...base, latest_low: 102.3, latest_high: 108.1, latest_equal: 105.2, schemes: [scheme("equal", 0.991), scheme("best_fit", 0.991)] });
  assert.equal(covid[0], "Across all 231 weightings with each category between 10% and 40%, the index for Oct 2026 ranges from 102 to 108 (equal weights: 105).");
  assert.equal(covid[1], "Every one of them puts Spain at or above its pre-shock level.");
  assert.equal(covid[2], "Weights tuned to track GDP barely improve the match, so equal weights stay.");
  const euro = weightSummary({ ...base, latest_low: 108.9, latest_high: 109.7, latest_equal: 109.3, schemes: [scheme("equal", 0.921), scheme("best_fit", 0.963, { industry_trade: 0, labour: 0.9, consumer: 0.1 })] }, { labour: "Labour market" });
  assert.match(euro[2], /from 0\.92 to 0\.96, but only by putting 90% on Labour market/);
  const gfc = weightSummary({ ...base, latest_low: 82.4, latest_high: 95.1, latest_equal: 88.8, schemes: [scheme("equal", -0.015), scheme("best_fit", 0.053)] });
  assert.equal(gfc[1], "Every one of them puts Spain still short of its pre-shock level.");
  assert.match(gfc[2], /^No weighting tracks GDP for this shock \(best 0\.05\)/);
  const energy = weightSummary({ ...base, latest_low: 106.1, latest_high: 109, latest_equal: 107.6, schemes: [scheme("equal", null)] });
  assert.match(energy[2], /no GDP match to tune/);
});

test("early-read and overlapping-shock notes", () => {
  const recent = { index: [{}, {}], headline: { indicators_used: 6, indicators_total: 7 } };
  assert.equal(earlyRead(recent), "Early read: only 2 months of data so far, from 6 of 7 indicators. The picture can change as more data arrives.");
  assert.equal(earlyRead({ ...recent, index: new Array(6).fill({}) }), null);
  const shocks = [
    { key: "energy_2022", label: "2022 energy shock", shock: "2022-03" },
    { key: "covid_2020", label: "2020 Covid-19", shock: "2020-03" },
  ];
  assert.match(overlapNote({ key: "custom", shock: "2020-06" }, shocks), /^The year before Jun 2020 overlaps the 2020 Covid-19 shock or the two years after it/);
  assert.match(overlapNote({ key: "energy_2022", shock: "2022-03" }, shocks), /2020 Covid-19 shock/); // 2021 was a rebound year
  assert.equal(overlapNote({ key: "covid_2020", shock: "2020-03" }, shocks), null);
  assert.equal(overlapNote({ key: "custom", shock: "2016-01" }, shocks), null);
  assert.match(overlapNote({ key: "custom", shock: "2023-06" }, shocks), /overlaps the 2022 energy shock or the two years after it, so/); // no "shock shock"
});
