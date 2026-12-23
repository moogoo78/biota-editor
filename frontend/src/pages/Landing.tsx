import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { useAuth } from "../auth";
import Logo from "../components/Logo";
import Icon from "../components/Icon";

const FEATURES = [
  { key: "sync", icon: "sync" },
  { key: "specimens", icon: "tag" },
  { key: "images", icon: "image" },
  { key: "text", icon: "pen" },
  { key: "keys", icon: "key" },
  { key: "export", icon: "download" },
] as const;

const STEPS = ["publish", "enrich", "export"] as const;

const SOURCES = [
  { key: "taicol", name: "TaiCOL", href: "https://taicol.tw" },
  { key: "tbia", name: "TBIA · ISLAND", href: "https://tbiadata.tw" },
  { key: "inat", name: "iNaturalist", href: "https://www.inaturalist.org" },
  { key: "taieol", name: "TaiEOL", href: "https://taieol.tw" },
] as const;

/** Public introduction page: shown at "/" to signed-out visitors, and at "/about" to everyone. */
export default function Landing() {
  const { t, i18n } = useTranslation();
  const { user } = useAuth();
  const start = user ? "/" : "/login";
  const startLabel = user ? t("landing.openPubs") : t("landing.start");

  return (
    <div className="landing">
      {!user && (
        <header className="topbar">
          <Link to="/" className="brand" aria-label={t("app.name")}><Logo /></Link>
          <div className="spacer" />
          <button className="btn ghost small" onClick={() => i18n.changeLanguage(i18n.language === "zh" ? "en" : "zh")}>
            <Icon name="globe" /> {i18n.language === "zh" ? "EN" : "中文"}
          </button>
          <Link to="/login" className="btn primary small">{t("auth.login")}</Link>
        </header>
      )}

      <section className="lp-hero">
        <div className="lp-hero-text">
          <p className="lp-eyebrow">{t("landing.eyebrow")}</p>
          <h1>{t("landing.title")}</h1>
          <p className="lp-lead">{t("landing.lead")}</p>
          <div className="row lp-cta">
            <Link to={start} className="btn primary lp-btn">{startLabel}</Link>
            <a href="#features" className="btn lp-btn">{t("landing.more")}</a>
          </div>
        </div>

        {/* a sample checklist entry, set the way the exported PDF sets it */}
        <figure className="lp-sample card" aria-label={t("landing.sampleLabel")}>
          <div className="lp-sample-head">
            <span className="lp-chip">{t("landing.sampleLabel")}</span>
            <span className="muted small">PDF · DOCX · JSON</span>
          </div>
          <div className="lp-sample-body">
            <p className="lp-name"><b>1.</b> <i>Begonia formosana</i> (Hayata) Masam.</p>
            <p className="lp-common">{t("landing.sampleCommon")}</p>
            <p className="lp-syn"><i>Begonia laciniata</i> Roxb. var. <i>formosana</i> Hayata</p>
            <p className="lp-par">{t("landing.sampleDesc")}</p>
            <p className="lp-par"><b>{t("landing.sampleSpecLabel")}</b> {t("landing.sampleSpec")}</p>
            <div className="lp-thumbs" aria-hidden="true"><span /><span /><span /></div>
          </div>
        </figure>
      </section>

      <section id="features" className="lp-section">
        <h2>{t("landing.featuresTitle")}</h2>
        <div className="lp-grid">
          {FEATURES.map((f) => (
            <div key={f.key} className="card lp-feature">
              <span className="lp-icon"><Icon name={f.icon} size={22} /></span>
              <h3>{t(`landing.f.${f.key}.t`)}</h3>
              <p className="muted">{t(`landing.f.${f.key}.d`)}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="lp-section">
        <h2>{t("landing.howTitle")}</h2>
        <ol className="lp-steps">
          {STEPS.map((s, i) => (
            <li key={s} className="card">
              <span className="lp-step-no">{i + 1}</span>
              <h3>{t(`landing.s.${s}.t`)}</h3>
              <p className="muted">{t(`landing.s.${s}.d`)}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="lp-section">
        <h2>{t("landing.sourcesTitle")}</h2>
        <div className="lp-sources">
          {SOURCES.map((s) => (
            <a key={s.key} href={s.href} target="_blank" rel="noreferrer" className="lp-source">
              <b>{s.name}</b>
              <span className="muted small">{t(`landing.src.${s.key}`)}</span>
            </a>
          ))}
        </div>
      </section>

      <section className="lp-final">
        <h2>{t("landing.finalTitle")}</h2>
        <p className="muted">{t("landing.finalLead")}</p>
        <Link to={start} className="btn primary lp-btn">{startLabel}</Link>
      </section>

      <footer className="lp-footer muted small">
        <Logo size={20} /> <span>{t("landing.footer")}</span>
      </footer>
    </div>
  );
}
