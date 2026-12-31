import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { useQuery } from "@tanstack/react-query";
import { api, ApiError } from "../api/client";
import type { PublicCard, PublicChecklist, PublicItem } from "../api/types";
import Html from "../components/Html";
import Icon from "../components/Icon";
import { Img, MediaBase, SpecimenThumb, SpecimenViewer } from "../components/SpecimenMedia";

/* The published checklist as an illustrated guide (圖鑑): a gallery of its names,
   and a page for each. Laid out after species123's gallery and species pages. */

const commons = (c: { common_names: string | null }) => (c.common_names || "").split("|").map((s) => s.trim()).filter(Boolean);
const paragraphs = (html: string) => html.split(/<br\s*\/?>/i).map((s) => s.trim()).filter(Boolean);

function usePublic<T>(path: string) {
  return useQuery({
    queryKey: ["public", path],
    queryFn: () => api.get<T>(`/public/checklists/${path}`),
    retry: (n, e) => n < 1 && !(e instanceof ApiError && [403, 404].includes(e.status)),
  });
}

function useTitle(title?: string) {
  useEffect(() => {
    if (!title) return;
    const old = document.title;
    document.title = title;
    return () => { document.title = old; };
  }, [title]);
}

function Shell({ pubId, title, children }: { pubId?: number; title?: string; children: React.ReactNode }) {
  const { t, i18n } = useTranslation();
  const zh = i18n.language === "zh";
  return (
    <div className="pw" lang={zh ? "zh-Hant" : "en"}>
      <header className="topbar">
        {pubId ? <Link to={`/checklist/${pubId}`} className="pw-brand">{title}</Link> : <span />}
        <div className="spacer" />
        <button className="btn ghost small" onClick={() => i18n.changeLanguage(zh ? "en" : "zh")}>
          <Icon name="globe" /> {zh ? "EN" : "中文"}
        </button>
      </header>
      <main>{children}</main>
      <footer className="pw-foot"><Link to="/">{t("web.madeWith")}</Link></footer>
    </div>
  );
}

function Pending({ error }: { error: Error | null }) {
  const { t } = useTranslation();
  const missing = error instanceof ApiError && error.status === 404;
  const sinicaOnly = error instanceof ApiError && error.status === 403;
  return (
    <Shell>
      <div className="pw-message">
        {!error ? <p className="muted">{t("common.loading")}</p>
          : missing ? <><h1>{t("web.notFound")}</h1><p className="muted">{t("web.notFoundLead")}</p></>
          : sinicaOnly ? <><h1>{t("web.sinicaOnly")}</h1><p className="muted">{t("web.sinicaOnlyLead")}</p></>
          : <p>{t("web.failed")}</p>}
      </div>
    </Shell>
  );
}

function RankLabel({ rank }: { rank: PublicCard["rank"] }) {
  const { i18n } = useTranslation();
  return rank ? <span className="pw-rank">{i18n.language === "zh" ? rank[1].split("|")[0] : rank[0]}</span> : null;
}

const COVER_WAIT = 8000; // ms before giving up on a server that never answers

function Card({ pubId, c }: { pubId: number; c: PublicCard }) {
  const { t } = useTranslation();
  const [common] = commons(c);
  const [n, setN] = useState(0); // which cover: moves on when one fails or stalls
  const [loaded, setLoaded] = useState(false);
  const [near, setNear] = useState(false);
  const box = useRef<HTMLSpanElement>(null);
  const cover = c.covers[n];
  const next = () => { setLoaded(false); setN((x) => x + 1); };

  useEffect(() => {
    if (near || !box.current) return;
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) setNear(true); }, { rootMargin: "300px" });
    io.observe(box.current);
    return () => io.disconnect();
  }, [near]);
  useEffect(() => {
    if (!near || !cover || loaded) return;
    const timer = setTimeout(next, COVER_WAIT);
    return () => clearTimeout(timer);
  }, [near, n, loaded]); // eslint-disable-line

  return (
    <Link className="pw-card" to={`/checklist/${pubId}/${c.id}`}>
      <span ref={box} className={`pw-photo ${cover?.specimen ? "is-sheet" : ""}`}>
        {!loaded && (
          <span className="pw-blank">
            {c.excerpt ? <span className="pw-excerpt">{c.excerpt}</span> : <Icon name="image" size={28} />}
            {!c.covers.length && <span className="pw-blank-note">{t("web.noPhoto")}</span>}
          </span>
        )}
        {near && cover && (
          <img key={cover.url} src={cover.url} alt={c.scientific_name} className={loaded ? "" : "is-loading"}
            onLoad={() => setLoaded(true)} onError={next} />
        )}
        {loaded && cover && (cover.specimen
          ? <span className="pw-sheet">{t("web.sheet")}</span>
          : cover.credit && <span className="pw-credit">{cover.credit}</span>)}
      </span>
      <span className="pw-card-body">
        {common && <b>{common}</b>}
        <Html className={common ? "pw-sci" : "pw-sci lead"} html={c.name_html || c.scientific_name} />
      </span>
    </Link>
  );
}

export function PublicChecklistPage() {
  const { pubId } = useParams();
  const { t, i18n } = useTranslation();
  const { data, error } = usePublic<PublicChecklist>(pubId!);
  useTitle(data?.title);
  if (!data) return <Pending error={error} />;

  // names above species rank head the group that follows them, in checklist order
  const groups: { head: PublicCard | null; species: PublicCard[] }[] = [];
  for (const i of data.items) {
    if (!i.is_species) groups.push({ head: i, species: [] });
    else {
      if (!groups.length) groups.push({ head: null, species: [] });
      groups[groups.length - 1].species.push(i);
    }
  }
  const byId = new Map(data.items.map((i) => [i.id, i]));
  const n = data.items.filter((i) => i.is_species).length;

  return (
    <Shell pubId={data.id} title={data.title}>
      <section className="pw-head">
        <div className="pw-wrap">
          <h1>{data.title}</h1>
          <p className="muted">{[data.author, t("web.species", { n }),
            t("web.publishedAt", { at: new Date(data.published_at + "Z").toLocaleDateString(i18n.language === "zh" ? "zh-TW" : "en-GB") })].filter(Boolean).join(" · ")}</p>
        </div>
      </section>
      <div className="pw-wrap pw-body">
        {groups.map((g, k) => (
          <section key={g.head?.id ?? k} className="pw-group">
            {g.head && (
              <header>
                <h2>
                  <RankLabel rank={g.head.rank} />
                  <Link to={`/checklist/${data.id}/${g.head.id}`}>
                    {commons(g.head)[0]} <Html html={g.head.name_html || g.head.scientific_name} />
                  </Link>
                  {g.head.name_authors && <span className="pw-author">{g.head.name_authors}</span>}
                </h2>
                {g.head.excerpt && <p>{g.head.excerpt} <Link to={`/checklist/${data.id}/${g.head.id}`}>{t("web.more")}</Link></p>}
              </header>
            )}
            {g.species.length > 0 && <div className="pw-grid">{g.species.map((c) => <Card key={c.id} pubId={data.id} c={c} />)}</div>}
          </section>
        ))}

        {data.keys.map((k) => (
          <section key={k.id} className="pw-section">
            <h2>{k.title || t("web.keys")}</h2>
            <div className="pw-key">
              {k.entries.map((e, j) => {
                const to = e.result_item_id ? byId.get(e.result_item_id) : undefined;
                return (
                  <div key={j} className="pw-lead" style={{ paddingLeft: e.indent_level * 16 }}>
                    <span><b>{e.number}.</b> <Html html={e.description} /></span>
                    <span className="pw-dots" />
                    {to ? <Link to={`/checklist/${data.id}/${to.id}`}><Html html={to.name_html || to.scientific_name} /></Link>
                      : e.result_couplet ? <span>{t("web.goto", { n: e.result_couplet })}</span> : null}
                  </div>
                );
              })}
            </div>
          </section>
        ))}

        {data.literatures.length > 0 && (
          <section className="pw-section">
            <h2>{t("web.literature")}</h2>
            {data.literatures.map((l, i) => <Html key={i} as="p" className="pw-ref" html={l} />)}
          </section>
        )}
      </div>
    </Shell>
  );
}

export function PublicItemPage() {
  const { pubId, itemId } = useParams();
  const { t } = useTranslation();
  const { data: it, error } = usePublic<PublicItem>(`${pubId}/items/${itemId}`);
  const [viewing, setViewing] = useState<PublicItem["specimens"][number] | null>(null);
  useEffect(() => { window.scrollTo(0, 0); setViewing(null); }, [itemId]);
  const names = it ? commons(it) : [];
  useTitle(it && [names[0], it.scientific_name].filter(Boolean).join(" ") + " · " + it.checklist_title);
  if (!it) return <Pending error={error} />;

  const hero = it.images[0];
  const texts = (["description", "distribution", "note"] as const).filter((f) => it[f]?.trim());
  const sections = [
    ...(it.images.length > 1 ? ["photos"] : []), ...texts, "names", ...(it.specimens.length ? ["specimens"] : []),
  ];

  return (
    <Shell pubId={Number(pubId)} title={it.checklist_title}>
      <section className="pw-head">
        <div className="pw-wrap">
          {hero && (
            <figure className="pw-hero">
              <a href={hero.link || hero.url} target="_blank" rel="noreferrer">
                <span className="pw-hero-bg" style={{ backgroundImage: `url(${JSON.stringify(hero.thumb_url || hero.url)})` }} />
                <img src={hero.url} alt={it.scientific_name} />
              </a>
              <figcaption>{[hero.caption, hero.attribution || hero.license].filter(Boolean).join(" · ")}</figcaption>
            </figure>
          )}
          <RankLabel rank={it.rank} />
          <h1><Html html={it.name_html || it.scientific_name} /> <span className="pw-author">{it.name_authors}</span></h1>
          {names[0] && <p className="pw-common">{names[0]}</p>}
          <nav className="pw-tabs">
            {sections.map((s) => <a key={s} href={`#${s}`}>{t(`web.${s}`)}</a>)}
          </nav>
        </div>
      </section>

      <div className="pw-wrap pw-body pw-article">
        {it.images.length > 1 && (
          <section id="photos" className="pw-section">
            <h2>{t("web.photos")}</h2>
            <div className="pw-grid photos">
              {it.images.map((im) => (
                <a key={im.id} className="pw-photo" href={im.link || im.url} target="_blank" rel="noreferrer" title={im.attribution || undefined}>
                  <Img src={im.thumb_url || im.url} alt={im.caption || it.scientific_name} fallback={<Icon name="image" size={28} />} />
                  <span className="pw-credit">{im.attribution || im.license}</span>
                </a>
              ))}
            </div>
            <p className="muted small">{t("web.photoCredit")}</p>
          </section>
        )}
        {texts.map((f) => (
          <section key={f} id={f} className="pw-section pw-text">
            <h2>{t(`web.${f}`)}</h2>
            {paragraphs(it[f]!).map((p, i) => <Html key={i} as="p" html={p} />)}
          </section>
        ))}
        <section id="names" className="pw-section pw-text">
          <h2>{t("web.names")}</h2>
          <Html as="p" html={it.usage_text || it.name_html || it.scientific_name} />
          {it.synonyms.length > 0 && <>
            <h3>{t("web.synonyms")}</h3>
            <ul>{it.synonyms.map((s, i) => <li key={i}><Html html={s} /></li>)}</ul>
          </>}
          {names.length > 1 && <><h3>{t("web.common")}</h3><p>{names.join("、")}</p></>}
        </section>
        {it.specimens.length > 0 && (
          <section id="specimens" className="pw-section">
            <h2>{t("web.specimens")}</h2>
            <MediaBase.Provider value="/public/items">
              <div className="pw-specs">
                {it.specimens.map((s) => (
                  <div key={s.id} className={s.has_media ? "pw-spec" : "pw-spec no-image"}>
                    {s.has_media && <SpecimenThumb itemId={it.id} occurrenceId={s.occurrence_id} label={s.display_text} size="card" onOpen={() => setViewing(s)} />}
                    <div>
                      {s.type_status && <span className="pill warn">{s.type_status}</span>}
                      <p>{s.display_text}</p>
                      {s.event_date && <p className="muted small">{s.event_date}</p>}
                      {s.link && <a className="small" href={s.link} target="_blank" rel="noreferrer">ISLAND <Icon name="external" size={12} /></a>}
                    </div>
                  </div>
                ))}
              </div>
              {viewing && <SpecimenViewer key={viewing.id} itemId={it.id} occurrenceId={viewing.occurrence_id} label={viewing.display_text}
                link={viewing.link} onClose={() => setViewing(null)} />}
            </MediaBase.Provider>
          </section>
        )}
        <nav className="pw-pager">
          {it.prev ? <Link to={`/checklist/${pubId}/${it.prev.id}`}><small>← {t("web.prev")}</small><span>{commons(it.prev)[0]} <Html html={it.prev.name_html || it.prev.scientific_name} /></span></Link> : <span />}
          {it.next && <Link className="next" to={`/checklist/${pubId}/${it.next.id}`}><small>{t("web.next")} →</small><span>{commons(it.next)[0]} <Html html={it.next.name_html || it.next.scientific_name} /></span></Link>}
        </nav>
      </div>
    </Shell>
  );
}
