import Image from "next/image";
import { getTranslations } from "next-intl/server";

import { LogoMark } from "@/components/brand/Logo";
import { BOOK_OF_THE_MONTH as BOOK } from "@/content/books";
import { photo } from "@/content/photos";

/**
 * Book of the month, after Stripe's "Book of the week": the cover standing on a field
 * sampled from its own colours, and beside it what the book is and why we picked it.
 * A round COAN bookshelf seal marks the month.
 */
export async function BookOfMonth({ locale }: { locale: string }) {
  const t = await getTranslations("home.book");
  const cover = photo(BOOK.cover);
  const [y = 2026, m = 1] = BOOK.month.split("-").map(Number);
  const month = new Intl.DateTimeFormat(locale === "zh" ? "zh-CN" : "en-CA", { year: "numeric", month: "short" }).format(
    new Date(y, m - 1, 1),
  );

  return (
    <section className="home-section book" data-scene="sand" aria-labelledby="book-h">
      <div className="g-wrap">
        <h2 id="book-h" className="book__heading">
          {t("label")}
          <span>{t("lede")}</span>
        </h2>
        <article className="book__card">
          <div className="book__stage" style={{ ["--book-a" as string]: BOOK.tone[0], ["--book-b" as string]: BOOK.tone[1] }}>
            <div className="book__object">
              <Image
                src={cover.src}
                alt={t("coverAlt")}
                width={BOOK.coverSize.width}
                height={BOOK.coverSize.height}
                sizes="(max-width: 900px) 60vw, 360px"
                className="book__cover"
              />
            </div>
          </div>
          <div className="book__body">
            <Seal month={month} ring={t("seal")} />
            <h3 className="book__title">
              {t("title")}
              <span>{t("subtitle")}</span>
            </h3>
            <p className="book__byline">
              {t("author")} · {BOOK.year}
            </p>
            <dl className="book__facts">
              <dt>{t("editionLabel")}</dt>
              <dd>{t("edition")}</dd>
              {t.has("honours") ? (
                <>
                  <dt>{t("honoursLabel")}</dt>
                  <dd>{t("honours")}</dd>
                </>
              ) : null}
            </dl>
            <div className="book__text">
              <h4>{t("aboutTitle")}</h4>
              <p>{t("about")}</p>
              <h4>{t("whyTitle")}</h4>
              <p>{t("why")}</p>
            </div>
            <div className="book__where">
              <p>{t("where")}</p>
              <ul>
                <li>
                  <a href={BOOK.library} target="_blank" rel="noopener noreferrer">
                    <span className="book__chip-mark book__chip-mark--library" aria-hidden="true">
                      <svg viewBox="0 0 24 24"><path d="M4 5.5h5a3 3 0 0 1 3 3V19a2.5 2.5 0 0 0-2.5-2.5H4zM20 5.5h-5a3 3 0 0 0-3 3V19a2.5 2.5 0 0 1 2.5-2.5H20z" /></svg>
                    </span>
                    {t("library")}
                  </a>
                </li>
                <li>
                  <a href={BOOK.publisher.url} target="_blank" rel="noopener noreferrer">
                    <span className="book__chip-mark" aria-hidden="true">{BOOK.publisher.name.charAt(0)}</span>
                    <span translate="no">{BOOK.publisher.name}</span>
                  </a>
                </li>
              </ul>
            </div>
          </div>
        </article>
      </div>
    </section>
  );
}

/** Round seal: the mark in the middle, the month under it, and a ring of text that turns slowly. */
function Seal({ month, ring }: { month: string; ring: string }) {
  return (
    <div className="book__seal" aria-label={month} role="img">
      <svg viewBox="0 0 120 120" className="book__seal-ring" aria-hidden="true">
        <defs>
          <path id="book-seal-path" d="M60 60m-46 0a46 46 0 1 1 92 0a46 46 0 1 1-92 0" />
        </defs>
        <circle cx="60" cy="60" r="57" />
        <circle cx="60" cy="60" r="36" />
        <text>
          <textPath href="#book-seal-path" textLength="288" lengthAdjust="spacing">
            {ring}
          </textPath>
        </text>
      </svg>
      <span className="book__seal-core" aria-hidden="true">
        <LogoMark className="book__seal-mark" />
        <span>{month}</span>
      </span>
    </div>
  );
}
