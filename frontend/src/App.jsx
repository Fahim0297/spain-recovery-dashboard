import { useCallback, useState } from "react";

import { CategoryPanels, HardestHitPanel, IndexChart } from "./components/Charts.jsx";
import { CompareShocks } from "./components/Compare.jsx";
import { Method, WatchList } from "./components/Context.jsx";
import { Header, ShockBar } from "./components/Header.jsx";
import { Hero } from "./components/Hero.jsx";
import { IndicatorTable } from "./components/Indicators.jsx";
import { useApi } from "./hooks.js";

const POLL_MS = 3000;
const MAX_POLLS = 60; // stop waiting after three minutes

export default function App() {
  const [preset, setPreset] = useState(null); // null = the default shock
  const [custom, setCustom] = useState("");
  const [version, setVersion] = useState(0); // bumps after a refresh to reload everything
  const [refreshing, setRefreshing] = useState(false);
  const [message, setMessage] = useState("");

  const query = custom ? `custom=${custom}` : preset ? `shock=${preset}` : "";
  const v = `v=${version}`;
  const recovery = useApi(`/api/recovery?${query}&${v}`);
  const context = useApi(`/api/context?${query}&${v}`);
  const pulse = useApi(`/api/pulse?${v}`);
  const status = useApi(`/api/status?${v}`);
  const shocks = useApi("/api/shocks");
  const range = useApi(`/api/custom-range?${v}`);
  const compare = useApi(`/api/compare?${custom ? `custom=${custom}` : ""}&${v}`);
  const sensitivity = useApi(`/api/sensitivity?${query}&${v}`);

  const refresh = useCallback(async () => {
    setRefreshing(true);
    setMessage("");
    try {
      const before = status.data?.last_refresh;
      await fetch("/api/refresh", { method: "POST" });
      let done = false;
      for (let attempt = 0; attempt < MAX_POLLS && !done; attempt++) {
        await new Promise((resolve) => setTimeout(resolve, POLL_MS));
        const now = await fetch("/api/status").then((r) => r.json());
        done = !now.refreshing && now.last_refresh !== before;
      }
      setVersion((n) => n + 1);
      setMessage(done ? "Data checked just now." : "Still checking the sources. Showing the data we have.");
    } catch {
      setMessage("Could not reach the data service. Check that the backend is running, then try again.");
    } finally {
      setRefreshing(false);
    }
  }, [status.data]);

  const choosePreset = (key) => {
    setCustom("");
    setPreset(key);
  };

  return (
    <div className="page" id="top">
      <Header status={status.data} onRefresh={refresh} refreshing={refreshing} message={message} />
      <ShockBar
        shocks={shocks.data}
        selected={preset}
        custom={custom}
        onPreset={choosePreset}
        onCustom={setCustom}
        range={range.data}
      />
      <Body
        recovery={recovery}
        context={context.data}
        pulse={pulse.data}
        status={status.data}
        compare={compare.data}
        sensitivity={sensitivity.data}
        shocks={shocks.data}
        query={query}
      />
      <footer className="colophon">
        Data from Eurostat, INE, Red Eléctrica and the ECB; weather data by{" "}
        <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Open-Meteo.com</a> (
        <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">CC BY 4.0</a>), combined
        into a population-weighted temperature. Built as a prototype with FastAPI and React.
      </footer>
    </div>
  );
}

function Body({ recovery, context, pulse, status, compare, sensitivity, shocks, query }) {
  if (recovery.error && !recovery.data) {
    return (
      <p className="state">
        The data service is not answering ({recovery.error.message}). Start it with <code>make backend</code>, then reload this page.
      </p>
    );
  }
  if (!recovery.data) return <p className="state">Loading the latest data.</p>;
  const r = recovery.data;
  return (
    <main style={{ opacity: recovery.loading ? 0.6 : 1, transition: "opacity 120ms" }}>
      {recovery.error && <p className="reason">{recovery.error.message}</p>}
      <Hero recovery={r} context={context} shocks={shocks} />
      <div className="grid-2">
        <IndexChart recovery={r} />
        <HardestHitPanel hit={r.hardest_hit} window={r.window} />
      </div>
      <CategoryPanels recovery={r} />
      <IndicatorTable recovery={r} query={query} />
      <WatchList context={context} pulse={pulse} />
      <CompareShocks compare={compare} selectedKey={r.window.key} />
      <Method
        validation={r.validation}
        sensitivity={sensitivity}
        groupNames={Object.fromEntries(r.groups.map((g) => [g.id, g.name]))}
        status={status}
      />
    </main>
  );
}
