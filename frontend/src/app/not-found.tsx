import Link from "next/link";

import "@/styles/tokens.css";
import "@/styles/base.css";
import "@/styles/components.css";

/** Requests that never matched a locale (e.g. /foo.php). Bilingual by design. */
export default function GlobalNotFound() {
  return (
    <html lang="en">
      <body>
        <main className="l-container l-section">
          <h1 className="t-h1">Page not found · 页面不存在</h1>
          <p className="t-lead" style={{ marginTop: 16 }}>
            <Link className="c-link" href="/zh">返回首页</Link> · <Link className="c-link" href="/en">Go to the home page</Link>
          </p>
        </main>
      </body>
    </html>
  );
}
