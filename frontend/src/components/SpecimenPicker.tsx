import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useInfiniteQuery, useMutation, useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { Facets, Item, Occurrence, OccurrencePage, Specimen } from "../api/types";
import { SortableList } from "./Sortable";
import TitleSpecimenCheck from "./TitleSpecimenCheck";
import Icon from "./Icon";
import { SpecimenThumb, SpecimenViewer } from "./SpecimenMedia";
import { useItemSave } from "./useItemSave";

const PAGE = 50;
const range = (n: number) => Array.from({ length: n }, (_, i) => i + 1);
type FacetKey = "county" | "type_status" | "dataset_name";
const FACETS: [FacetKey, string][] = [["county", "spec.county"], ["type_status", "spec.typeStatus"], ["dataset_name", "spec.dataset"]];

interface Pick { occurrence_id: string; display_text: string; record: Record<string, unknown>; link?: string | null; label: string }

type View = "table" | "gallery";
const VIEW_KEY = "biotaeditor.specimenView";
const savedView = (): View => {
  try { return localStorage.getItem(VIEW_KEY) === "gallery" ? "gallery" : "table"; } catch { return "table"; }
};

const occLabel = (o: Occurrence) => [
  o.scientific_name, [o.recorded_by, o.record_number].filter(Boolean).join(" "),
  [o.institution_code, o.catalog_number].filter(Boolean).join(" "),
].filter(Boolean).join(" · ");

const fromOcc = (o: Occurrence): Pick => ({
  occurrence_id: o.id, display_text: o.display_text, record: o, link: o.link,
  label: [o.scientific_name, o.county, o.standard_date, o.type_status].filter(Boolean).join(" · "),
});

const fromSaved = (s: Specimen): Pick => ({
  occurrence_id: s.occurrence_id, display_text: s.display_text, record: {}, link: s.link,
  label: [s.scientific_name, s.county, s.event_date, s.type_status].filter(Boolean).join(" · "),
});

export default function SpecimenPicker({ item, pubId }: { item: Item; pubId: number }) {
  const { t } = useTranslation();
  const [picks, setPicks] = useState<Pick[]>(() => item.specimens.map(fromSaved));
  useEffect(() => setPicks(item.specimens.map(fromSaved)), [item]);

  const [mode, setMode] = useState<"names" | "text">("names");
  const [names, setNames] = useState<string[]>(item.search_names);
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [sel, setSel] = useState<Record<FacetKey, string[]>>({ county: [], type_status: [], dataset_name: [] });
  const [hasMedia, setHasMedia] = useState(false);
  useEffect(() => { setNames(item.search_names); setSel({ county: [], type_status: [], dataset_name: [] }); }, [item.id]); // eslint-disable-line

  const [view, setView] = useState<View>(savedView);
  const chooseView = (v: View) => {
    setView(v);
    try { localStorage.setItem(VIEW_KEY, v); } catch { /* private mode */ }
  };
  // the specimen whose images are open; occ is set for candidates, which can be picked from the viewer
  const [viewing, setViewing] = useState<{ id: string; label: string; link?: string | null; occ?: Occurrence } | null>(null);
  const openOcc = (o: Occurrence) => setViewing({ id: o.id, label: occLabel(o), link: o.link, occ: o });

  const params = {
    ...(mode === "text" ? { q } : { names }),
    county: sel.county, type_status: sel.type_status, dataset_name: sel.dataset_name, has_media: hasMedia,
  };
  const enabled = mode === "text" ? q.length > 0 : names.length > 0;

  const res = useInfiniteQuery({
    queryKey: ["specimens", item.id, params],
    queryFn: ({ pageParam }) => api.get<OccurrencePage>(`/items/${item.id}/specimen-candidates`, { ...params, limit: PAGE, offset: pageParam }),
    initialPageParam: 0,
    getNextPageParam: (last) => (last.offset + last.items.length < last.total ? last.offset + PAGE : undefined),
    enabled,
  });
  const facets = useQuery({
    queryKey: ["specimen-facets", item.id, mode === "text" ? q : names],
    queryFn: () => api.get<Facets>(`/items/${item.id}/specimen-facets`, mode === "text" ? { q } : { names }),
    enabled,
  });

  const save = useItemSave(item.id, pubId, (list: Pick[]) =>
    api.put<Item>(`/items/${item.id}/specimens`, list.map(({ occurrence_id, display_text, record }) => ({ occurrence_id, display_text, record }))));
  const commit = (next: Pick[]) => { setPicks(next); save.mutate(next); };

  const pickedIds = new Set(picks.map((p) => p.occurrence_id));
  const toggle = (o: Occurrence) => {
    if (pickedIds.has(o.id)) commit(picks.filter((p) => p.occurrence_id !== o.id));
    else commit([...picks, fromOcc(o)]);
  };

  const [perCounty, setPerCounty] = useState(2);
  const [maxTotal, setMaxTotal] = useState(6);
  const preselect = useMutation({
    mutationFn: (itemId: number) => api.get<{ items: Occurrence[] }>(`/items/${itemId}/specimen-preselect`,
      { ...params, per_county: perCounty, max_total: maxTotal }),
    // the author may have moved on to another name while this was loading
    onSuccess: ({ items }, itemId) => { if (itemId === item.id && items.length) commit([...picks, ...items.map(fromOcc)]); },
  });
  useEffect(() => preselect.reset(), [item.id]); // eslint-disable-line
  const toggleFacet = (k: FacetKey, v: string) =>
    setSel({ ...sel, [k]: sel[k].includes(v) ? sel[k].filter((x) => x !== v) : [...sel[k], v] });

  const rows = res.data?.pages.flatMap((p) => p.items) || [];
  const total = res.data?.pages[0]?.total ?? 0;
  const anyFilter = sel.county.length + sel.type_status.length + sel.dataset_name.length > 0 || hasMedia;

  return (
    <div className="picker">
      <TitleSpecimenCheck item={item} />
      <section className="picked-section">
        <div className="section-head">
          <h3>{t("spec.picked", { n: picks.length })}</h3>
          <span className="muted small">{save.isPending ? "…" : picks.length > 1 ? t("spec.dragHint") : ""}</span>
        </div>
        {save.error && <div className="error small">{(save.error as Error).message}</div>}
        {picks.length === 0 ? <div className="muted small">{t("spec.none")}</div> : (
        <div className="picked">
        <SortableList items={picks} getId={(p) => p.occurrence_id} onChange={commit}
          render={(p, i, handle) => (
            <div className="pick-row">
              {handle}
              <SpecimenThumb itemId={item.id} occurrenceId={p.occurrence_id} label={p.label}
                onOpen={() => setViewing({ id: p.occurrence_id, label: p.display_text, link: p.link })} />
              <div className="grow">
                <div className="small muted">{p.label}</div>
                <input value={p.display_text} aria-label="display text"
                  onChange={(e) => setPicks(picks.map((x, j) => (j === i ? { ...x, display_text: e.target.value } : x)))}
                  onBlur={() => { if (p.display_text !== item.specimens.find((s) => s.occurrence_id === p.occurrence_id)?.display_text) save.mutate(picks); }} />
              </div>
              {p.link && <a className="btn ghost small link-btn" href={p.link} target="_blank" rel="noreferrer" title={t("spec.open")}>ISLAND <Icon name="external" size={14} /></a>}
              <button className="btn ghost small danger" onClick={() => commit(picks.filter((x) => x.occurrence_id !== p.occurrence_id))}>{t("spec.remove")}</button>
            </div>
          )} />
        </div>
        )}
      </section>

      <section className="candidates">
        <h3>{t("spec.candidates")}</h3>
        <div className="row gap wrap">
          <div className="seg">
            <button className={mode === "names" ? "on" : ""} onClick={() => setMode("names")}>{t("spec.byNames")}</button>
            <button className={mode === "text" ? "on" : ""} onClick={() => setMode("text")}>{t("spec.byText")}</button>
          </div>
          {mode === "names" ? (
            <div className="chips">
              {item.search_names.map((n, i) => (
                <button key={n} className={`chip ${names.includes(n) ? "on" : ""}`} title={i === 0 ? "accepted" : "synonym"}
                  onClick={() => setNames(names.includes(n) ? names.filter((x) => x !== n) : [...names, n])}>
                  {names.includes(n) && <Icon name="check" size={14} stroke={2.5} />}
                  <i>{n}</i>{i > 0 && <span className="chip-sub"> syn.</span>}
                </button>
              ))}
            </div>
          ) : (
            <form className="row gap" onSubmit={(e) => { e.preventDefault(); setQ(text.trim()); }}>
              <input value={text} placeholder="Hayata, 合歡山, TAI 12345…" onChange={(e) => setText(e.target.value)} />
              <button className="btn">{t("spec.search")}</button>
            </form>
          )}
        </div>

        {facets.data && (
          <div className="facets">
            {FACETS.map(([k, label]) => (facets.data[k]?.length ? (
              <div key={k} className="facet">
                <span className="facet-label">{t(label)}</span>
                <div className="chips">
                  {(k === "county" ? facets.data[k] : facets.data[k].slice(0, 12)).map((f) => (
                    <button key={f.value} className={`chip small ${sel[k].includes(f.value) ? "on" : ""}`} onClick={() => toggleFacet(k, f.value)}>
                      {f.value} <span className="muted">{f.count}</span>
                    </button>
                  ))}
                </div>
              </div>
            ) : null))}
            <label className="small row gap"><input type="checkbox" checked={hasMedia} onChange={(e) => setHasMedia(e.target.checked)} /> {t("spec.hasMedia")}</label>
            {anyFilter && <button className="link small" onClick={() => { setSel({ county: [], type_status: [], dataset_name: [] }); setHasMedia(false); }}>{t("spec.clearFilters")}</button>}
            {facets.data.county?.length > 0 && (
              <div className="preselect">
                <div className="row gap wrap">
                  <label className="row gap">{t("spec.perCounty")}
                    <select value={perCounty} onChange={(e) => setPerCounty(+e.target.value)}>
                      {range(5).map((n) => <option key={n}>{n}</option>)}
                    </select>
                  </label>
                  <label className="row gap">{t("spec.maxTotal")}
                    <select value={maxTotal} onChange={(e) => setMaxTotal(+e.target.value)}>
                      {range(20).map((n) => <option key={n}>{n}</option>)}
                    </select>
                  </label>
                  <button className="btn" disabled={preselect.isPending || save.isPending} onClick={() => preselect.mutate(item.id)}>
                    {preselect.isPending ? t("common.loading") : t("spec.preselect")}
                  </button>
                  <span className="small" role="status">{preselect.data && (preselect.data.items.length
                    ? t("spec.preselected", { n: preselect.data.items.length }) : t("spec.preselectNone"))}</span>
                </div>
                <div className="muted small">{t("spec.preselectHint")}</div>
                {preselect.error && <div className="error small">{(preselect.error as Error).message}</div>}
              </div>
            )}
          </div>
        )}

        {res.error && <div className="notice">{t("spec.upstreamDown", { msg: (res.error as Error).message })}</div>}
        {res.isLoading && enabled && <div className="muted">{t("common.loading")}</div>}
        {res.data && (
          <div className="section-head">
            <span className="muted small">{t("spec.total", { n: total })}</span>
            <div className="seg">
              <button className={view === "table" ? "on" : ""} aria-pressed={view === "table"} onClick={() => chooseView("table")}>{t("spec.table")}</button>
              <button className={view === "gallery" ? "on" : ""} aria-pressed={view === "gallery"} onClick={() => chooseView("gallery")}>{t("spec.gallery")}</button>
            </div>
          </div>
        )}
        {res.data && rows.length === 0 && <div className="muted">{t("spec.noResults")}</div>}

        {rows.length > 0 && view === "gallery" && (
          <div className="spec-grid">
            {rows.map((o) => {
              const on = pickedIds.has(o.id);
              return (
                <article key={o.id} className={`spec-card ${on ? "on" : ""}`}>
                  <SpecimenThumb size="card" itemId={item.id} occurrenceId={o.id} hasMedia={!!o.thumbnail} label={occLabel(o)} onOpen={() => openOcc(o)} />
                  <button className={`pick-box ${on ? "on" : ""}`} onClick={() => toggle(o)} aria-pressed={on}
                    aria-label={on ? t("spec.remove") : t("spec.add")}><Icon name={on ? "check" : "plus"} stroke={2.5} /></button>
                  <div className="spec-card-text">
                    <div className="spec-card-name"><i>{o.scientific_name}</i>{o.type_status && <span className="pill">{o.type_status}</span>}</div>
                    <div>{[o.recorded_by, o.record_number].filter(Boolean).join(" ")}</div>
                    <div className="muted">{[[o.county, o.locality].filter(Boolean).join(" "), o.standard_date || o.year].filter(Boolean).join(", ")}</div>
                    <a href={o.link} target="_blank" rel="noreferrer" title={t("spec.open")}>{[o.institution_code, o.catalog_number].filter(Boolean).join(" ") || "ISLAND"} <Icon name="external" size={13} /></a>
                  </div>
                </article>
              );
            })}
          </div>
        )}
        {rows.length > 0 && view === "table" && (
          <div className="table-wrap">
            <table className="occ">
              <thead><tr><th /><th>{t("spec.image")}</th><th>Name</th><th>Collector / No.</th><th>Locality</th><th>Date</th><th>Inst. / Cat.</th><th>Type</th><th /></tr></thead>
              <tbody>
                {rows.map((o) => {
                  const on = pickedIds.has(o.id);
                  return (
                    <tr key={o.id} className={on ? "on" : ""}>
                      <td><button className={`pick-box ${on ? "on" : ""}`} onClick={() => toggle(o)} aria-pressed={on}
                        aria-label={on ? t("spec.remove") : t("spec.add")}><Icon name={on ? "check" : "plus"} stroke={2.5} /></button></td>
                      <td><SpecimenThumb itemId={item.id} occurrenceId={o.id} hasMedia={!!o.thumbnail} label={occLabel(o)} onOpen={() => openOcc(o)} /></td>
                      <td><i>{o.scientific_name}</i></td>
                      <td>{[o.recorded_by, o.record_number].filter(Boolean).join(" ")}</td>
                      <td>{[o.county, o.locality].filter(Boolean).join(" ")}</td>
                      <td className="nowrap">{o.standard_date || o.year || ""}</td>
                      <td>{[o.institution_code, o.catalog_number].filter(Boolean).join(" ")}</td>
                      <td>{o.type_status}</td>
                      <td>
                        <span className="row-links">
                          <a href={o.link} target="_blank" rel="noreferrer" title={t("spec.open")} aria-label={t("spec.open")}><Icon name="external" /></a>
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        {res.hasNextPage && (
          <button className="btn" disabled={res.isFetchingNextPage} onClick={() => res.fetchNextPage()}>
            {res.isFetchingNextPage ? t("common.loading") : t("spec.more")}
          </button>
        )}
      </section>
      {viewing && (
        <SpecimenViewer key={viewing.id} itemId={item.id} occurrenceId={viewing.id} label={viewing.label} link={viewing.link}
          picked={pickedIds.has(viewing.id)} onToggle={viewing.occ && (() => toggle(viewing.occ!))} onClose={() => setViewing(null)} />
      )}
    </div>
  );
}
