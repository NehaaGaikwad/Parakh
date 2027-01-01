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

const day = (iso: string) => new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short" });

export function NewsList({ limit }: { limit: number }) {
  const { news, failed } = useNews();
  const [all, setAll] = useState(false);
  if (!news) return <div className="empty-state" role="status">{failed ? "News is unavailable right now." : "Fetching today’s headlines…"}</div>;
  if (!news.items.length) return <div className="empty-state">No recent food headlines could be fetched. Check back later.</div>;
  return (
    <>
      <ol className="news-list">
        {news.items.slice(0, all ? undefined : limit).map((item) => (
          <li key={item.url}>
            <a href={item.url} target="_blank" rel="noreferrer">
              <span>{item.source} · {day(item.published)}</span>
              <b>{item.title}</b>
            </a>
          </li>
        ))}
      </ol>
      <div className="news-foot">
        <small>{news.updated_at && `Updated ${new Date(news.updated_at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" })}. `}Headlines belong to their publishers and are not checked by Parakh.</small>
        {news.items.length > limit && <button type="button" className="ghost-button" onClick={() => setAll((value) => !value)}>{all ? "Show fewer" : `Show all ${news.items.length}`}</button>}
      </div>
    </>
  );
}
