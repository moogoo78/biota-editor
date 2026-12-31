import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import type { Publication, WebAccess } from "../api/types";
import Icon from "./Icon";

/** Puts the checklist on its public pages (/checklist/:id), or takes it off again. */
export default function PublishMenu({ pub }: { pub: Publication }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const [choice, setChoice] = useState<WebAccess>(pub.web_access); // before publishing
  const access = pub.published_at ? pub.web_access : choice;
  const url = `${window.location.origin}/checklist/${pub.id}`;
  const set = useMutation({
    mutationFn: (to: WebAccess | null) => to
      ? api.post<Publication>(`/publications/${pub.id}/publish`, { access: to })
      : api.post<Publication>(`/publications/${pub.id}/unpublish`),
    onSuccess: (p) => {
      setChoice(p.web_access);
      qc.setQueryData(["publication", pub.id], p);
      qc.invalidateQueries({ queryKey: ["publications"] });
      qc.removeQueries({ queryKey: ["public"] });
    },
  });
  const copy = async () => {
    try { await navigator.clipboard.writeText(url); setCopied(true); setTimeout(() => setCopied(false), 2000); }
    catch { /* no clipboard permission: the field can be copied by hand */ }
  };

  return (
    <div className="popover-wrap">
      <button className={`btn ${pub.published_at ? "on" : ""}`} aria-expanded={open} onClick={() => setOpen(!open)}>
        <Icon name="globe" /> {t("web.button")}{pub.published_at && <span className="pill on-web">{t(pub.web_access === "sinica" ? "web.onSinica" : "web.on")}</span>}
      </button>
      {open && (
        <div className="popover right publish-menu" role="dialog" aria-label={t("web.button")}>
          {pub.published_at ? (
            <>
              <div className="row gap">
                <input readOnly value={url} aria-label={t("web.copy")} onFocus={(e) => e.target.select()} />
                <button className="btn small" onClick={copy}>{copied ? t("web.copied") : t("web.copy")}</button>
              </div>
              <p>{t("web.live")}</p>
            </>
          ) : (
            <><p>{t("web.lead")}</p><p>{t("web.includes")}</p><p>{t("web.live")}</p></>
          )}
          <label>{t("web.access")}
            <select value={access} disabled={set.isPending} onChange={(e) => {
              const to = e.target.value as WebAccess;
              if (pub.published_at) set.mutate(to); else setChoice(to);
            }}>
              <option value="anyone">{t("web.anyone")}</option>
              <option value="sinica">{t("web.sinica")}</option>
            </select>
          </label>
          {access === "sinica" && <p>{t("web.sinicaHint")}</p>}
          {pub.n_unlicensed > 0 && <p className="warn-text">{t("web.unlicensed", { n: pub.n_unlicensed })}</p>}
          {set.error && <p className="error">{(set.error as Error).message}</p>}
          <div className="row gap">
            {pub.published_at ? (
              <>
                <a className="btn primary small" href={`/checklist/${pub.id}`} target="_blank" rel="noreferrer"><Icon name="external" size={14} /> {t("web.open")}</a>
                <div className="spacer" />
                <button className="btn ghost small danger" disabled={set.isPending} onClick={() => set.mutate(null)}>{t("web.unpublish")}</button>
              </>
            ) : (
              <button className="btn primary small" disabled={set.isPending} onClick={() => set.mutate(choice)}>{t("web.publish")}</button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
