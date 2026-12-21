/**
 * /.well-known/security.txt (RFC 9116): where to report a vulnerability. The contact form is always
 * listed; the email address only when CONTACT_EMAIL is configured. The RFC asks for an expiry less
 * than a year away; it is computed from the request date, since both contacts come from the running
 * configuration and cannot go stale on their own.
 */
export const dynamic = "force-dynamic";

const VALID_DAYS = 180;

export function GET() {
  const base = (process.env.SITE_URL ?? "http://localhost:3000").replace(/\/$/, "");
  const email = process.env.CONTACT_EMAIL?.trim();
  const expires = new Date(Date.now() + VALID_DAYS * 86_400_000);
  expires.setUTCHours(0, 0, 0, 0);
  const lines = [
    ...(email ? [`Contact: mailto:${email}`] : []),
    `Contact: ${base}/en/contact`,
    `Expires: ${expires.toISOString().replace(/\.\d{3}Z$/, "Z")}`,
    "Preferred-Languages: en, zh",
    `Canonical: ${base}/.well-known/security.txt`,
  ];
  return new Response(`${lines.join("\n")}\n`, {
    headers: { "content-type": "text/plain; charset=utf-8", "cache-control": "public, max-age=3600" },
  });
}
