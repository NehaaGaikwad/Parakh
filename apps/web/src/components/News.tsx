import { useEffect, useState } from "react";
import { api, type NewsResponse } from "../api/client";

const REFRESH_MS = 30 * 60 * 1000;

/** Latest headlines; re-checked while the page stays open. */
export function useNews() {
  const [news, setNews] = useState<NewsResponse | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let active = true;
    const load = () => api.latestNews().then((found) => { if (active) { setNews(found); setFailed(false); } }).catch(() => { if (active) setFailed(true); });
    void load();
    const timer = window.setInterval(load, REFRESH_MS);
    return () => { active = false; window.clearInterval(timer); };
  }, []);
  return { news, failed };
}

const day = (iso: string) => new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
// The server refreshes every three hours; a day without success means the feeds are failing.
const STALE_MS = 24 * 60 * 60 * 1000;

export function NewsList({ limit }: { limit: number }) {
  const { news, failed } = useNews();
  const [all, setAll] = useState(false);
  if (!news) return <div className="empty-state" role="status">{failed ? "News is unavailable right now." : "Fetching today’s headlines…"}</div>;
  if (!news.items.length) return <div className="empty-state">No recent food headlines could be fetched. Check back later.</div>;
  const stale = Boolean(news.updated_at && Date.now() - Date.parse(news.updated_at) > STALE_MS);
  return (
    <>
      {stale && <div className="notice">These headlines have not been refreshed for more than a day, so newer stories may be missing.</div>}
      <ol className="news-list">
        {news.items.slice(0, all ? undefined : limit).map((item) => (
          <li key={item.url}>
            <a href={item.url} target="_blank" rel="noreferrer">
              <span>{item.source} · <time dateTime={item.published}>{day(item.published)}</time></span>
              <b>{item.title}</b>
              {item.category && <em>{item.category}</em>}
              <span className="sr-only"> (opens in a new tab)</span>
            </a>
          </li>
        ))}
      </ol>
      <div className="news-foot">
        <small>{news.updated_at && `Updated ${new Date(news.updated_at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" })}. `}News is provided for general awareness. Headlines are attributed to their original publishers and are not independently verified by Parakh.</small>
        {news.items.length > limit && <button type="button" className="ghost-button" onClick={() => setAll((value) => !value)}>{all ? "Show fewer" : `Show all ${news.items.length}`}</button>}
      </div>
    </>
  );
}
