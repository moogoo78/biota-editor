import { createContext, useContext, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { SpecimenMedia } from "../api/types";
import Icon from "./Icon";

/** Where item media is asked: the editor's API, or the public one on published pages. */
export const MediaBase = createContext("/items");

/** All images of one specimen. ISLAND's list rows only carry the first URL, so
 *  this is asked per record, once its thumbnail scrolls into view. */
function useSpecimenMedia(itemId: number, occurrenceId: string, enabled = true) {
  const items = useContext(MediaBase);
  return useQuery({
    queryKey: ["specimen-media", occurrenceId],
    queryFn: () => api.get<SpecimenMedia>(`${items}/${itemId}/specimen-media/${encodeURIComponent(occurrenceId)}`),
    staleTime: Infinity,
    enabled,
  });
}

function useSeen<T extends Element>() {
  const ref = useRef<T>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    if (seen || !ref.current) return;
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) setSeen(true); }, { rootMargin: "200px" });
    io.observe(ref.current);
    return () => io.disconnect();
  }, [seen]);
  return { ref, seen };
}

/** <img> with `fallback` in its place when the source site fails, and `waiting`
 *  (default: the fallback) behind it until it arrives; some sites never answer.
 *  Give it key={src} so a new image starts clean. */
export function Img({ src, alt, fallback, waiting = fallback }: { src: string; alt: string; fallback: React.ReactNode; waiting?: React.ReactNode }) {
  const [state, setState] = useState<"waiting" | "ok" | "broken">("waiting");
  return (
    <>
      {state === "broken" ? fallback : state === "waiting" ? waiting : null}
      {state !== "broken" && <img src={src} alt={alt} loading="lazy" onLoad={() => setState("ok")} onError={() => setState("broken")} />}
    </>
  );
}

/** First image plus a count when there are more; opens the viewer. */
export function SpecimenThumb({ itemId, occurrenceId, hasMedia = true, label, onOpen, size = "row" }: {
  itemId: number; occurrenceId: string; hasMedia?: boolean; label: string; onOpen: () => void; size?: "row" | "card";
}) {
  const { t } = useTranslation();
  const { ref, seen } = useSeen<HTMLDivElement>();
  const { data, isError } = useSpecimenMedia(itemId, occurrenceId, hasMedia && seen);
  const images = data?.images ?? [];
  const cover = images[0];
  const n = images.length;
  return (
    <div ref={ref} className={`spec-thumb ${size}`}>
      {cover ? (
        <button onClick={onOpen} title={t("spec.viewImages", { n })} aria-label={`${t("spec.viewImages", { n })}: ${label}`}>
          <Img key={cover.thumb_url} src={cover.thumb_url} alt="" fallback={<Icon name="image" size={size === "card" ? 28 : 18} />} />
          {n > 1 && <span className="spec-count">{n}</span>}
        </button>
      ) : size === "card" ? (
        <span className="muted small">{isError ? t("spec.imagesUnavailable") : hasMedia && !data ? "…" : t("spec.noImage")}</span>
      ) : isError ? <span className="muted" title={t("spec.imagesUnavailable")}><Icon name="image" size={18} /></span> : null}
    </div>
  );
}

/** Modal viewer over one specimen's images. */
export function SpecimenViewer({ itemId, occurrenceId, label, link, picked, onToggle, onClose }: {
  itemId: number; occurrenceId: string; label: string; link?: string | null;
  picked?: boolean; onToggle?: () => void; onClose: () => void;
}) {
  const { t } = useTranslation();
  const { data } = useSpecimenMedia(itemId, occurrenceId);
  const images = data?.images ?? [];
  const [i, setI] = useState(0);
  const dlg = useRef<HTMLDialogElement>(null);
  useEffect(() => { if (dlg.current && !dlg.current.open) dlg.current.showModal(); }, []);
  const cur = images[i];
  const step = (d: number) => images.length && setI((i + d + images.length) % images.length);

  return (
    <dialog ref={dlg} className="viewer" aria-label={label} onClose={onClose}
      onClick={(e) => { if (e.target === dlg.current) dlg.current.close(); }}
      onKeyDown={(e) => { if (e.key === "ArrowLeft") step(-1); if (e.key === "ArrowRight") step(1); }}>
      <div className="viewer-body">
        <header className="viewer-head">
          <div className="grow">{label}</div>
          {images.length > 1 && <span className="muted small nowrap">{i + 1} / {images.length}</span>}
          <button className="btn ghost small" onClick={() => dlg.current?.close()} aria-label={t("spec.close")} title={t("spec.close")}><Icon name="x" /></button>
        </header>
        <div className="viewer-stage">
          {cur && <Img key={cur.url} src={cur.url} alt={label} waiting={<span className="muted">{t("common.loading")}</span>}
            fallback={<span className="muted">{t("spec.imageFailed")}</span>} />}
          {images.length > 1 && <>
            <button className="viewer-nav prev" onClick={() => step(-1)} aria-label={t("spec.prevImage")}><Icon name="back" size={22} /></button>
            <button className="viewer-nav next" onClick={() => step(1)} aria-label={t("spec.nextImage")}><Icon name="back" size={22} /></button>
          </>}
        </div>
        {images.length > 1 && (
          <div className="viewer-strip">
            {images.map((m, k) => (
              <button key={m.url} className={k === i ? "on" : ""} onClick={() => setI(k)} aria-label={`${k + 1} / ${images.length}`} aria-current={k === i}>
                <Img src={m.thumb_url} alt="" fallback={<Icon name="image" />} />
              </button>
            ))}
          </div>
        )}
        <footer className="viewer-foot">
          <span className="grow muted small viewer-credit">{[data?.rights_holder, data?.license].filter(Boolean).join(" · ")}</span>
          {cur && <a className="btn ghost small link-btn" href={cur.url} target="_blank" rel="noreferrer">{t("spec.original")} <Icon name="external" size={14} /></a>}
          {link && <a className="btn ghost small link-btn" href={link} target="_blank" rel="noreferrer">ISLAND <Icon name="external" size={14} /></a>}
          {onToggle && <button className={`btn small ${picked ? "" : "primary"}`} onClick={onToggle}>{picked ? t("spec.remove") : t("spec.add")}</button>}
        </footer>
      </div>
    </dialog>
  );
}
