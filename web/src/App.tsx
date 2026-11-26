import { BrowserRouter, Link, Navigate, Route, Routes, useParams } from "react-router-dom";
import Landing, { SiteHeader } from "./pages/Landing";

function SongPage() {
  const { id } = useParams<{ id: string }>();
  return (
    <div className="app-shell">
      <SiteHeader />
      <main className="loading-page">
        <h1>Preparing your song</h1>
        <p>
          Analysis runs on this machine. The chord timeline and fretboard will appear here as soon
          as it is ready.
        </p>
        <p className="song-id">{id}</p>
        <Link to="/">Back to start</Link>
      </main>
      <footer className="site-footer">
        <span>Local-first · acoustic guitar first</span>
        <span className="mono">E A D G B E</span>
      </footer>
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/song/:id" element={<SongPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
