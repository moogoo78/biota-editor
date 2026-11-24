import { useTranslation } from "react-i18next";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { Item, TitleSpecimens } from "../api/types";
import Icon from "./Icon";

/** Type sheets cited in the item's (and synonyms') usage text, checked against ISLAND. */
export default function TitleSpecimenCheck({ item }: { item: Item }) {
  const { t } = useTranslation();
  const res = useQuery({
    // the texts are in the key so editing a title re-checks it
    queryKey: ["title-specimens", item.id, item.usage_text, item.synonyms.map((s) => s.usage_text)],
    queryFn: () => api.get<TitleSpecimens>(`/items/${item.id}/title-specimens`),
  });
  if (res.error) return <div className="notice">{t("spec.upstreamDown", { msg: (res.error as Error).message })}</div>;
  const groups = res.data?.groups || [];
  if (!groups.length) return null;

  const refs = groups.flatMap((g) => g.refs);
  const missing = refs.filter((r) => r.n === 0).length;
  return (
    <section className="title-refs">
      <div className="section-head">
        <h3>{t("spec.titleRefs")}</h3>
        <span className="small muted">
          {t("spec.titleSummary", { n: refs.length, found: refs.length - missing, missing })}
        </span>
      </div>
      <div className="title-ref-grid">
      {groups.map((g) => (
        <div key={g.synonym_id ?? "accepted"} className="title-ref-group">
          <span className="small muted"><i>{g.name}</i>{g.source === "synonym" && " syn."}</span>
          <div className="chips">
            {g.refs.map((r) => {
              const state = r.n === 0 ? "missing" : r.n > 1 ? "ambiguous" : "found";
              return (
                <a key={r.ref} className={`ref-chip ref-${state}`} href={r.link} target="_blank" rel="noreferrer"
                  title={t(`spec.${state}`, { n: r.n })}>
                  <Icon name={r.n === 0 ? "x" : "check"} size={14} stroke={2.5} />
                  <b>{r.ref}</b>
                  {r.status && <span className="ref-status">{r.status}</span>}
                  {r.n > 1 && <span>×{r.n}</span>}
                  {r.n === 0 && <span>· {t("spec.missingShort")}</span>}
                </a>
              );
            })}
          </div>
        </div>
      ))}
      </div>
    </section>
  );
}
