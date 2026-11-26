import { Link } from "react-router-dom";

/** Compact header kept on the song page; the homepage uses a large centred title instead. */
export default function SiteHeader() {
  return (
    <header className="site-header">
      <Link className="brand" to="/" aria-label="Zchord home">
        <svg className="brand-mark" viewBox="0 0 28 28" aria-hidden="true" fill="none">
          <path
            d="M6 4v20M11 4v20M16 4v20M21 4v20M4 9h20M4 16h20"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
          />
          <circle cx="11" cy="9" r="2.2" fill="currentColor" />
          <circle cx="21" cy="16" r="2.2" fill="currentColor" />
        </svg>
        <span>zchord</span>
      </Link>
    </header>
  );
}
