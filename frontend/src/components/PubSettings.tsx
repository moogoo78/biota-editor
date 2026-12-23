import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import type { Literature, PubField, Publication } from "../api/types";
import { SortableList } from "./Sortable";

let uid = 0;
type Row = Literature & { _k: string };
const rows = (p: Publication): Row[] => p.literatures.map((l) => ({ ...l, _k: `l${uid++}` }));

const plain = (l: Literature) => ({ reference_id: l.reference_id, citation: l.citation });

export default function PubSettings({ pub }: { pub: Publication }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [title, setTitle] = useState(pub.title);
  const [author, setAuthor] = useState(pub.author);
  const [lits, setLits] = useState<Row[]>(() => rows(pub));
  useEffect(() => { setTitle(pub.title); setAuthor(pub.author); setLits(rows(pub)); }, [pub.id, pub.synced_at]); // eslint-disable-line

  const done = (p: Publication) => {
    qc.setQueryData(["publication", pub.id], p);
    qc.invalidateQueries({ queryKey: ["preview", pub.id] });
    qc.invalidateQueries({ queryKey: ["publications"] });
  };

  const save = useMutation({
    mutationFn: async () => {
      // send only what changed here: an open form may predate the last sync
      const next = lits.filter((l) => l.citation.trim()).map(plain);
      if (JSON.stringify(next) !== JSON.stringify(pub.literatures.filter((l) => l.citation.trim()).map(plain)))
        await api.put(`/publications/${pub.id}/literatures`, next);
      return api.patch<Publication>(`/publications/${pub.id}`, {
        ...(title !== pub.title && { title }), ...(author !== pub.author && { author }),
      });
    },
    onSuccess: (p) => { setTitle(p.title); setAuthor(p.author); setLits(rows(p)); done(p); },
  });
  const revert = useMutation({
    mutationFn: (field: PubField) => api.post<Publication>(`/publications/${pub.id}/revert`, { fields: [field] }),
    onSuccess: (p, field) => {
      if (field === "literatures") setLits(rows(p));
      else (field === "title" ? setTitle : setAuthor)(p[field]);
      done(p);
    },
  });
  const editedMark = (f: PubField) => pub.edited_fields.includes(f) && (
    <span className="small">
      <span className="pill warn">{t("text.edited")}</span>{" "}
      <button className="link" disabled={revert.isPending} onClick={() => revert.mutate(f)}>{t("text.revert")}</button>
    </span>
  );
  const field = (f: "title" | "author", value: string, set: (v: string) => void) => (
    <div className="pub-field">
      <div className="row between">
        <label htmlFor={`pub-${f}`}>{t(`editor.${f}`)}</label>
        {editedMark(f)}
      </div>
      <input id={`pub-${f}`} value={value} onChange={(e) => set(e.target.value)} />
    </div>
  );

  return (
    <div className="settings">
      {field("title", title, setTitle)}
      {field("author", author, setAuthor)}
      <div className="row between"><h3>{t("editor.literatures")}</h3>{editedMark("literatures")}</div>
      <SortableList items={lits} getId={(l) => l._k} onChange={setLits}
        render={(l, i, handle) => (
          <div className="pick-row">
            {handle}
            <textarea className="grow" rows={2} value={l.citation}
              onChange={(e) => setLits(lits.map((x, j) => (j === i ? { ...x, citation: e.target.value } : x)))} />
            <button className="btn ghost small danger" onClick={() => setLits(lits.filter((_, j) => j !== i))}>✕</button>
          </div>
        )} />
      <div className="row gap">
        <button className="btn" onClick={() => setLits([...lits, { reference_id: null, citation: "", _k: `l${uid++}` }])}>＋ {t("editor.addLit")}</button>
        <div className="spacer" />
        <button className="btn primary" disabled={save.isPending} onClick={() => save.mutate()}>{t("editor.save")}</button>
      </div>
      {save.isSuccess && <div className="muted small">{t("editor.saved")}</div>}
      {revert.error && <div className="error small">{(revert.error as Error).message}</div>}
      {save.error && <div className="error small">{(save.error as Error).message}</div>}
    </div>
  );
}
