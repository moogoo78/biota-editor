import { Navigate, Route, Routes } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { useAuth } from "./auth";
import TopBar from "./components/TopBar";
import Login from "./pages/Login";
import Publications from "./pages/Publications";
import Editor from "./pages/Editor";
import Landing from "./pages/Landing";
import { PublicChecklistPage, PublicItemPage } from "./pages/Public";

/** Published pages are the same for everyone, so they sit outside the sign-in gate. */
export default function App() {
  return (
    <Routes>
      <Route path="/checklist/:pubId" element={<PublicChecklistPage />} />
      <Route path="/checklist/:pubId/:itemId" element={<PublicItemPage />} />
      <Route path="*" element={<EditorApp />} />
    </Routes>
  );
}

function EditorApp() {
  const { user, ready } = useAuth();
  const { t } = useTranslation();
  if (!ready) return <div className="center muted">{t("common.loading")}</div>;
  if (!user) {
    return (
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/about" element={<Landing />} />
        <Route path="/login" element={<Login />} />
        <Route path="/signup" element={<Login initialMode="signup" />} />
        {/* deep links (/p/12) show the sign-in form and stay put, so they open after login */}
        <Route path="*" element={<Login />} />
      </Routes>
    );
  }
  return (
    <div className="app">
      <TopBar />
      <Routes>
        <Route path="/" element={<Publications />} />
        <Route path="/about" element={<Landing />} />
        <Route path="/p/:pubId" element={<Editor />} />
        <Route path="/p/:pubId/i/:itemId" element={<Editor />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  );
}
