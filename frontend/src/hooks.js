import { useEffect, useState } from "react";

/** Fetch JSON from the API. Keeps showing the previous data while new data loads. */
export function useApi(url) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  useEffect(() => {
    if (!url) return undefined;
    let cancelled = false;
    setState((s) => ({ ...s, loading: true }));
    fetch(url)
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.detail || `The data service answered ${response.status}`);
        return body;
      })
      .then((data) => !cancelled && setState({ data, error: null, loading: false }))
      .catch((error) => !cancelled && setState((s) => ({ ...s, error, loading: false })));
    return () => {
      cancelled = true;
    };
  }, [url]);
  return state;
}

const COLOR_TOKENS = [
  "ink", "ink-2", "ink-3", "grid", "axis", "hairline", "surface", "page", "index", "index-soft",
  "industry_trade", "labour", "consumer", "tourism_business", "above", "below",
  "shock-1", "shock-2", "shock-3", "shock-4",
];

function readColors() {
  const styles = getComputedStyle(document.documentElement);
  return Object.fromEntries(COLOR_TOKENS.map((t) => [t, styles.getPropertyValue(`--${t}`).trim()]));
}

/** Chart colours from the CSS tokens, updated when the system switches light/dark mode. */
export function useChartColors() {
  const [colors, setColors] = useState(readColors);
  useEffect(() => {
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const update = () => setColors(readColors());
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  return colors;
}

/**
 * Hover readout for small charts: returns the hovered data point and the chart handlers, so the
 * panel header can show the values instead of a tooltip box covering a small chart.
 */
export function useHoverPoint(data) {
  const [index, setIndex] = useState(null);
  const point = index === null ? null : (data[index] ?? null);
  const handlers = {
    onMouseMove: (state) => {
      const i = state?.isTooltipActive ? state.activeTooltipIndex : null;
      setIndex(i === null || i === undefined ? null : Number(i));
    },
    onMouseLeave: () => setIndex(null),
  };
  return [point, handlers];
}

/** True while a media query matches, e.g. useMediaQuery("(max-width: 640px)"). */
export function useMediaQuery(query) {
  const get = () => typeof window !== "undefined" && window.matchMedia(query).matches;
  const [matches, setMatches] = useState(get);
  useEffect(() => {
    const list = window.matchMedia(query);
    const update = () => setMatches(list.matches);
    update();
    list.addEventListener("change", update);
    return () => list.removeEventListener("change", update);
  }, [query]);
  return matches;
}
