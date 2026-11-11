import { GUIDES, text, type Guide } from "@/content/resources";
import { Link } from "@/i18n/navigation";

export function GuideList({ locale, guides = GUIDES }: { locale: string; guides?: Guide[] }) {
  return (
    <div className="resource-grid">
      {guides.map((guide) => (
        <Link key={guide.slug} className="resource-tile" href={`/stories/${guide.slug}`}>
          <h3>{text(guide.title, locale)}</h3>
          <p>{text(guide.summary, locale)}</p>
          <span className="source-note">{text(guide.scope, locale)} · Settlement.Org</span>
        </Link>
      ))}
    </div>
  );
}
