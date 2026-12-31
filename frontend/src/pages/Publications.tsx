import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import type { PublicationSummary } from "../api/types";

interface Available {
  namespace_id: number; publication_id: number | null;
  title: string | null; author: string | null; n_names: number | null; updated_at: string | null;
}
interface ImportOut { publication_id: number; status: string; counts: Record<string, number> }

export default function Publications() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [showImport, setShowImport] = useState(false);
  const pubs = useQuery({ queryKey: ["publications"], queryFn: () => api.get<PublicationSummary[]>("/publications") });
  const del = useMutation({
    mutationFn: (id: number) => api.del(`/publications/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["publications"] }),
  });

  return (
    <main className="page">
      <div className="row between">
        <h1>{t("pubs.title")}</h1>
        <button className="btn" onClick={() => setShowImport(true)}>＋ {t("pubs.importById")}</button>
      </div>
      {showImport && <ImportDialog onClose={() => setShowImport(false)} />}
      <NamespacePanel />
      {pubs.isLoading && <p className="muted">{t("common.loading")}</p>}
      {pubs.error && <p className="error">{t("common.error", { msg: (pubs.error as Error).message })}</p>}
      {pubs.data?.length === 0 && <p className="muted">{t("pubs.empty")}</p>}
      <div className="pub-grid">
        {pubs.data?.map((p) => (
          <div className="card pub-card" key={p.id}>
            <Link to={`/p/${p.id}`} className="pub-title">{p.title || `#${p.namespace_id}`}</Link>
            <div className="muted small">{p.author}</div>
            <div className="row small gap">
              <span className={`pill status-${p.status}`}>{t(`status.${p.status}`)}</span>
              {p.published_at && <span className="pill on-web">{t(p.web_access === "sinica" ? "web.onSinica" : "web.on")}</span>}
              <span className="muted">{t("pubs.items", { n: p.n_items })}</span>
              <span className="muted">ns {p.namespace_id}</span>
            </div>
            {p.synced_at && (
              <div className="muted small">{t("pubs.synced", { at: new Date(p.synced_at + "Z").toLocaleString() })}</div>
            )}
            <div className="row gap">
              <Link className="btn" to={`/p/${p.id}`}>{t("pubs.open")}</Link>
              <button className="btn ghost danger" onClick={() => { if (confirm(t("pubs.confirmDelete"))) del.mutate(p.id); }}>
                {t("pubs.delete")}
              </button>
            </div>
          </div>
        ))}
      </div>
    </main>
  );
}

/** The user's TaiCOL namespaces not imported yet: pick some, or import them all. */
function NamespacePanel() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const avail = useQuery({ queryKey: ["available"], queryFn: () => api.get<Available[]>("/namespaces/available"), retry: 0 });
  const [picked, setPicked] = useState<Set<number>>(new Set());
  const [busy, setBusy] = useState<{ done: number; total: number } | null>(null);
  const [errors, setErrors] = useState<string[]>([]);
  const todo = (avail.data || []).filter((a) => !a.publication_id);

  const run = async (ids: number[]) => {
    setErrors([]);
    setBusy({ done: 0, total: ids.length });
    const errs: string[] = [];
    for (const [n, id] of ids.entries()) {
      try { await api.post<ImportOut>("/publications/import", { namespace_id: id }); }
      catch (x) { errs.push(`${id}: ${(x as Error).message}`); }
      setBusy({ done: n + 1, total: ids.length });
      qc.invalidateQueries({ queryKey: ["publications"] });
    }
    setErrors(errs);
    setPicked(new Set());
    setBusy(null);
    qc.invalidateQueries({ queryKey: ["available"] });
  };
  const toggle = (id: number) => setPicked((s) => {
    const n = new Set(s);
    if (n.has(id)) n.delete(id); else n.add(id);
    return n;
  });

  if (avail.isLoading) return <div className="card ns-panel muted small">{t("pubs.loadingNs")}</div>;
  if (avail.error) return <div className="card ns-panel muted small">{t("pubs.loadAvailable")}</div>;
  if (!todo.length && !errors.length) return null;

  return (
    <section className="card ns-panel">
      <div className="row between wrap gap">
        <div>
          <h2>{t("pubs.available")}</h2>
          <div className="muted small">{t("pubs.notImported", { n: todo.length })}</div>
        </div>
        <div className="row gap">
          <button className="btn" disabled={!!busy || picked.size === 0} onClick={() => run([...picked])}>
            {t("pubs.importSelected", { n: picked.size })}
          </button>
          <button className="btn primary" disabled={!!busy || !todo.length} onClick={() => run(todo.map((a) => a.namespace_id))}>
            {busy ? t("pubs.importing", busy) : t("pubs.importAll", { n: todo.length })}
          </button>
        </div>
      </div>
      <ul className="ns-list">
        {todo.map((a) => (
          <li key={a.namespace_id}>
            <label className="row gap">
              <input type="checkbox" checked={picked.has(a.namespace_id)} disabled={!!busy}
                onChange={() => toggle(a.namespace_id)} />
              <span className="grow">
                <b>{a.title || t("pubs.untitled")}</b>
                <span className="muted small">
                  {" "}· ns {a.namespace_id}
                  {a.n_names != null && <> · {t("pubs.items", { n: a.n_names })}</>}
                  {a.author && <> · {a.author}</>}
                  {a.updated_at && <> · {a.updated_at.slice(0, 10)}</>}
                </span>
              </span>
            </label>
          </li>
        ))}
      </ul>
      {errors.map((e) => <div key={e} className="error small">{e}</div>)}
    </section>
  );
}

function ImportDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const nav = useNavigate();
  const qc = useQueryClient();
  const [nsId, setNsId] = useState("");
  const avail = useQuery({ queryKey: ["available"], queryFn: () => api.get<Available[]>("/namespaces/available"), retry: 0 });
  const imp = useMutation({
    mutationFn: (namespace_id: number) => api.post<ImportOut>("/publications/import", { namespace_id }),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ["publications"] });
      nav(`/p/${r.publication_id}`);
    },
  });
  const submit = (e: FormEvent) => { e.preventDefault(); if (nsId) imp.mutate(Number(nsId)); };

  return (
    <div className="modal-bg" onClick={onClose}>
      <form className="card modal" onClick={(e) => e.stopPropagation()} onSubmit={submit}>
        <h2>{t("pubs.import")}</h2>
        <div className="muted small">{t("pubs.available")}</div>
        {avail.isLoading && <div className="muted small">{t("common.loading")}</div>}
        {avail.error && <div className="muted small">{t("pubs.loadAvailable")}</div>}
        <div className="chips">
          {avail.data?.map((a) => (
            <button type="button" key={a.namespace_id} className={`chip ${String(a.namespace_id) === nsId ? "on" : ""}`}
              onClick={() => setNsId(String(a.namespace_id))}>
              {a.namespace_id}{a.publication_id ? ` · ${t("pubs.imported")}` : ""}
            </button>
          ))}
        </div>
        <label>{t("pubs.namespaceId")}
          <input inputMode="numeric" pattern="[0-9]+" required value={nsId} onChange={(e) => setNsId(e.target.value)} />
        </label>
        {imp.error && <div className="error">{(imp.error as Error).message}</div>}
        <div className="row gap end">
          <button type="button" className="btn ghost" onClick={onClose}>{t("editor.cancel")}</button>
          <button className="btn primary" disabled={imp.isPending}>{imp.isPending ? t("common.loading") : t("pubs.import")}</button>
        </div>
      </form>
    </div>
  );
}
