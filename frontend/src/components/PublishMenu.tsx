import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import type { Publication } from "../api/types";
import Icon from "./Icon";

/** Puts the checklist on its public pages (/checklist/:id), or takes it off again. */
export default function PublishMenu({ pub }: { pub: Publication }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const url = `${window.location.origin}/checklist/${pub.id}`;
  const set = useMutation({
    mutationFn: (on: boolean) => api.post<Publication>(`/publications/${pub.id}/${on ? "publish" : "unpublish"}`),
    onSuccess: (p) => {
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
        <Icon name="globe" /> {t("web.button")}{pub.published_at && <span className="pill on-web">{t("web.on")}</span>}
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
          {pub.n_unlicensed > 0 && <p className="warn-text">{t("web.unlicensed", { n: pub.n_unlicensed })}</p>}
          {set.error && <p className="error">{(set.error as Error).message}</p>}
          <div className="row gap">
            {pub.published_at ? (
              <>
                <a className="btn primary small" href={`/checklist/${pub.id}`} target="_blank" rel="noreferrer"><Icon name="external" size={14} /> {t("web.open")}</a>
                <div className="spacer" />
                <button className="btn ghost small danger" disabled={set.isPending} onClick={() => set.mutate(false)}>{t("web.unpublish")}</button>
              </>
            ) : (
              <button className="btn primary small" disabled={set.isPending} onClick={() => set.mutate(true)}>{t("web.publish")}</button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
