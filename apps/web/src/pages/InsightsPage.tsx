import { useState } from "react";
import { NewsList } from "../components/News";
import { EVIDENCE_SOURCES } from "../lib/evidence";
import { GUIDES, guideOfTheDay, type Guide, type Topic } from "../lib/guides";
import { photo, PHOTO_CREDITS, type PhotoName } from "../lib/photos";

const BOOKMARKS = "parakh-insight-bookmarks";
const readBookmarks = (): string[] => { try { return JSON.parse(localStorage.getItem(BOOKMARKS) ?? "[]") as string[]; } catch { return []; } };

function Points({ guide }: { guide: Guide }) {
  return <ul>{guide.points.map((point) => <li key={point}>{point}</li>)}</ul>;
}

export function InsightsPage() {
  const [topic, setTopic] = useState<"All" | "Saved" | Topic>("All");
  const [bookmarks, setBookmarks] = useState(readBookmarks);
  const featured = guideOfTheDay();
  const visible = GUIDES.filter((guide) => (topic === "All" ? guide.id !== featured.id : topic === "Saved" ? bookmarks.includes(guide.id) : guide.topic === topic));
  const toggle = (id: string) => setBookmarks((current) => {
    const next = current.includes(id) ? current.filter((item) => item !== id) : [...current, id];
    localStorage.setItem(BOOKMARKS, JSON.stringify(next));
    return next;
  });
  const save = (guide: Guide) => <button type="button" className="bookmark" aria-pressed={bookmarks.includes(guide.id)} onClick={() => toggle(guide.id)}>{bookmarks.includes(guide.id) ? "✓ Saved" : "Save"}</button>;
  const source = (guide: Guide) => <a href={guide.source} target="_blank" rel="noreferrer">{guide.sourceLabel}</a>;

  return (
    <>
      <div className="page-head">
        <span className="eyebrow">{new Date().toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" })}</span>
        <h1>Insights</h1>
        <p>Today’s food and labelling headlines, with clear guides to reading a pack. Educational, not individual nutrition advice.</p>
      </div>

      <article className="feature">
        <img src={photo(featured.image)} alt="" />
        <div>
          <span className="eyebrow">Guide of the day · {featured.topic}</span>
          <h2>{featured.title}</h2>
          <p>{featured.summary}</p>
          <Points guide={featured} />
          <div className="guide-foot">{source(featured)}{save(featured)}</div>
        </div>
      </article>

      <section className="block">
        <div className="block-head"><h2>Latest food news</h2></div>
        <NewsList limit={8} />
      </section>

      <section className="block">
        <div className="block-head"><h2>Label guides</h2></div>
        <div className="chips" role="group" aria-label="Filter guides">
          {(["All", "Labels", "Nutrition", "Ingredients", "Saved"] as const).map((item) => <button type="button" key={item} className={topic === item ? "active" : ""} onClick={() => setTopic(item)}>{item}</button>)}
        </div>
        {visible.length === 0 && <div className="empty-state">No saved guides yet.</div>}
        <div className="guide-grid">
          {visible.map((guide) => (
            <article className="guide" key={guide.id}>
              <img src={photo(guide.image)} alt="" loading="lazy" />
              <div>
                <span className="eyebrow">{guide.topic}</span>
                <h3>{guide.title}</h3>
                <p>{guide.summary}</p>
                <details><summary>Key points</summary><Points guide={guide} /></details>
                <div className="guide-foot">{source(guide)}{save(guide)}</div>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="block evidence-sources">
        <div className="block-head"><h2>Sources and limits</h2></div>
        <p>Regulations describe labelling obligations. Dietary recommendations and public-health guidance apply to populations, not individual products.</p>
        {EVIDENCE_SOURCES.map((item) => <article key={item.id}><b>{item.organization}</b><span>{item.kind.replace(/_/g, " ")} · {item.publicationOrVersionDate}</span><p>{item.title}{item.threshold ? `: ${item.threshold} ${item.unit}` : ""}. {item.context}</p><a href={item.url} target="_blank" rel="noreferrer">Original source</a></article>)}
        <details className="credits">
          <summary>Photo credits</summary>
          <ul>{(Object.keys(PHOTO_CREDITS) as PhotoName[]).map((name) => { const credit = PHOTO_CREDITS[name]; return <li key={name}><a href={credit.page} target="_blank" rel="noreferrer">{credit.title}</a> by {credit.author} ({credit.license}), cropped and resized.</li>; })}</ul>
        </details>
      </section>
    </>
  );
}
