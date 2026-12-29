import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { LogoEngraving } from "@/components/brand/Logo";
import { BookOfMonth } from "@/components/home/BookOfMonth";
import { HeroSlideshow, type Slide } from "@/components/home/HeroSlideshow";
import { EarthLights } from "@/components/home/EarthLights";
import { JobTicker } from "@/components/home/JobTicker";
import { ScrollScene } from "@/components/home/ScrollScene";
import { StoryBand } from "@/components/home/StoryBand";
import { ReviewDemo } from "@/components/career/ReviewDemo";
import { ArrowDot, Cta } from "@/components/ui/Cta";
import { Icon, type IconName } from "@/components/ui/Icon";
import { Photo, photoCredit } from "@/components/ui/Photo";
import { RiseOnScroll } from "@/components/ui/RiseOnScroll";
import { HERO_SLIDES, photo, toneBackground } from "@/content/photos";
import { Link } from "@/i18n/navigation";
import { alternates } from "@/lib/alternates";
import { formatDate } from "@/lib/format";
import type { HomePayload, JobCard, JobSummary } from "@/lib/types";
import { backend } from "@/server/backend";

// Django invalidates the jobs summary on each crawl. Keep the other home data on its own cache.
export const revalidate = 0;

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  return { alternates: alternates(locale, "/") };
}

async function loadJobs(): Promise<JobSummary | null> {
  try {
    return await backend<JobSummary>("/jobs/summary", { auth: false });
  } catch {
    return null; // the ticker simply does not render
  }
}

/** Newest postings across the fields, interleaved so one field never fills the strip. */
function newest(summary: JobSummary | null, limit = 24): JobCard[] {
  const lists = (summary?.categories ?? []).map((c) => c.latest);
  const out: JobCard[] = [];
  for (let i = 0; out.length < limit && lists.some((l) => l[i]); i++) {
    for (const l of lists) if (l[i] && out.length < limit) out.push(l[i]!);
  }
  return out;
}

const PRODUCT: { key: "review" | "jobs" | "mentors"; icon: IconName; href: string }[] = [
  { key: "review", icon: "doc", href: "/assistant/career" },
  { key: "jobs", icon: "briefcase", href: "/employment/jobs" },
  { key: "mentors", icon: "users", href: "/mentorship" },
];

async function loadHome(): Promise<HomePayload | null> {
  try {
    return await backend<HomePayload>("/home", { auth: false, revalidate: 60 });
  } catch {
    return null; // the editorial frame still renders if the API is down
  }
}

export default async function HomePage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, data, jobs] = await Promise.all([getTranslations("home"), loadHome(), loadJobs()]);
  const content = data?.content;
  const nextEvent = data?.events?.[0];
  const posts = (data?.forum ?? []).slice(0, 5);
  const hotPost = posts[0];

  const titleLines = content?.hero_title ? content.hero_title.split("\n") : (t.raw("hero.lines") as string[]);
  const slides: Slide[] = HERO_SLIDES.map((id, i) => {
    const p = photo(id);
    const { caption, credit } = photoCredit(id, locale, t("hero.photoBy"));
    return { id, src: p.src, position: p.position, background: toneBackground(p), caption, credit, label: t("hero.show", { n: i + 1, caption }) };
  });
  const pillars = t.raw("pillars.items") as { word: string; body: string }[];

  return (
    <>
      <ScrollScene />
      <RiseOnScroll />

      {/* Scenes: the page background and text colour follow the section in view (ScrollScene) */}
      <div className="scene" data-scene-root data-active="dark">
      {/* 1. Hero: rotating photographs, the slogan, one line about COAN, one featured link */}
      <section className="hero" data-tone="dark" aria-labelledby="hero-title">
        <div className="g-wrap g-12 hero__inner">
          <h1 id="hero-title" className="t-display hero__title">
            {titleLines.map((line, i) => (
              <span key={line} className="hero__line" data-reveal style={{ ["--i" as string]: i }}>
                {line}
              </span>
            ))}
          </h1>
          <p className="hero__lead" data-reveal style={{ ["--i" as string]: 2 }}>
            {t("hero.lead")}
          </p>
          {/* Always "Who we are": upcoming events have their own band further down the page */}
          <Link href="/about" className="hero__feature glass glass--dark" data-reveal style={{ ["--i" as string]: 3 }}>
            <span>
              <span className="hero__feature-label">{t("hero.aboutLabel")}</span>
              <span className="hero__feature-title">{t("hero.aboutTitle")}</span>
            </span>
            <Photo id="coan-planting-volunteers" sizes="160px" className="hero__feature-img" />
          </Link>
        </div>
        {/* After the text in source order, so keyboard users reach the content before the photo controls */}
        <HeroSlideshow
          slides={slides}
          labels={{ pause: t("hero.pause"), photos: t("hero.photos") }}
        />
      </section>

      {/* 2. Statement over the world at night: routes converging on Canada */}
      <section className="home-section connect" data-scene="dark" aria-labelledby="statement">
        <div className="g-wrap connect__grid">
          <div className="statement">
            <h2 id="statement" className="t-duo t-duo--lg">
              {t("statement.lead")} <span className="t-duo__rest">{t("statement.rest")}</span>
            </h2>
            <Cta href="/about">{t("statement.cta")}</Cta>
          </div>
        </div>
        <EarthLights className="connect__map" />
      </section>

      {/* 3. Mission in three words, divided by hairlines */}
      <section className="g-wrap pillars-band" data-scene="dark" aria-labelledby="pillars-h">
        <h2 id="pillars-h" className="t-duo pillars__head" data-rise>
          {t("pillarsHead.lead")} <span className="t-duo__rest">{t("pillarsHead.rest")}</span>
        </h2>
        <ul className="pillars">
          {pillars.map((p, i) => (
            <li key={p.word} data-rise style={{ ["--i" as string]: i }}>
              <span className="pillars__word">{p.word}</span>
              <p>{p.body}</p>
            </li>
          ))}
        </ul>
      </section>

      {/* 4. What we do: the résumé review as a live product frame, then three ways in */}
      <section className="home-section product guides" data-scene="light" aria-labelledby="product-h">
        <div className="g-wrap">
          <h2 id="product-h" className="t-duo" data-rise>
            {t("product.lead")} <span className="t-duo__rest">{t("product.rest")}</span>
          </h2>
          <div className="product__stage" data-rise>
            <ReviewDemo />
          </div>
          <ul className="tri">
            {PRODUCT.map((c, i) => (
              <li key={c.key} data-rise style={{ ["--i" as string]: i }}>
                <span className="icon-tile"><Icon name={c.icon} size={22} /></span>
                <p className="t-duo-sm">
                  <b>{t(`product.${c.key}.strong`)}</b> {t(`product.${c.key}.rest`)}
                </p>
                <Link className="c-link-arrow" href={c.href}>{t(`product.${c.key}.cta`)}</Link>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <JobTicker
        jobs={newest(jobs)}
        total={jobs?.total ?? 0}
        updated={jobs?.updated_at ? formatDate(jobs.updated_at, locale, { hour: "numeric", minute: "2-digit" }) : null}
      />

      {/* 5. Programs: white cards, each a photograph above its tag and title */}
      <section className="home-section programs guides" data-scene="mist" aria-labelledby="programs-h">
        <div className="g-wrap">
          <h2 id="programs-h" className="t-duo" data-rise>
            {t("programsHead.lead")} <span className="t-duo__rest">{t("programsHead.rest")}</span>
          </h2>
        </div>
        <ul className="g-wrap pcards">
          <li data-rise style={{ ["--i" as string]: 0 }}>
            <Link href={nextEvent ? `/events/${nextEvent.slug}` : "/events"} className="pcard pcard--wide">
              <span className="pcard__media"><Photo id="thousand-islands" sizes="(max-width: 900px) 100vw, 60vw" /></span>
              <span className="pcard__body">
                <span className="pcard__tags">
                  <span>{t("programs.events.tag")}</span>
                  {nextEvent ? <time dateTime={nextEvent.starts_at}>{formatDate(nextEvent.starts_at, locale, { weekday: "long" })}</time> : null}
                  {nextEvent ? <span>{nextEvent.is_online ? t("programs.online") : nextEvent.city}</span> : null}
                </span>
                <span className="pcard__title">{nextEvent?.title ?? t("programs.events.fallback")}</span>
              </span>
            </Link>
          </li>
          <li data-rise style={{ ["--i" as string]: 1 }}>
            <Link href="/employment" className="pcard">
              <span className="pcard__media"><Photo id="service-interview" sizes="(max-width: 900px) 100vw, 30vw" /></span>
              <span className="pcard__body">
                <span className="pcard__tags"><span>{t("programs.employment.tag")}</span></span>
                <span className="pcard__title">{t("programs.employment.title")}</span>
              </span>
            </Link>
          </li>
          <li data-rise style={{ ["--i" as string]: 2 }}>
            <Link href="/assistant" className="pcard">
              <span className="pcard__media"><Photo id="assistant-team" sizes="(max-width: 900px) 100vw, 30vw" /></span>
              <span className="pcard__body">
                <span className="pcard__tags"><span>{t("programs.assistant.tag")}</span></span>
                <span className="pcard__title">{t("programs.assistant.title")}</span>
              </span>
            </Link>
          </li>
          <li data-rise style={{ ["--i" as string]: 3 }}>
            <Link href="/mentorship" className="pcard">
              <span className="pcard__media"><Photo id="mentor-laptop" sizes="(max-width: 900px) 100vw, 30vw" /></span>
              <span className="pcard__body">
                <span className="pcard__tags"><span>{t("programs.mentorship.tag")}</span></span>
                <span className="pcard__title">{t("programs.mentorship.title")}</span>
              </span>
            </Link>
          </li>
          <li data-rise style={{ ["--i" as string]: 4 }}>
            <Link href={hotPost ? `/forum/p/${hotPost.id}` : "/forum"} className="pcard">
              <span className="pcard__media"><Photo id="toronto-islands" sizes="(max-width: 900px) 100vw, 30vw" /></span>
              <span className="pcard__body">
                <span className="pcard__tags">
                  <span>{t("programs.forum.tag")}</span>
                  {hotPost ? <span>{hotPost.community.name}</span> : null}
                </span>
                <span className="pcard__title">{hotPost?.title ?? t("programs.forum.fallback")}</span>
              </span>
            </Link>
          </li>
          <li data-rise style={{ ["--i" as string]: 5 }}>
            <Link href="/volunteer" className="pcard pcard--row">
              <span className="pcard__media"><Photo id="chikanishing" sizes="(max-width: 900px) 100vw, 66vw" /></span>
              <span className="pcard__body">
                <span className="pcard__tags"><span>{t("programs.volunteer.tag")}</span></span>
                <span className="pcard__title">{t("programs.volunteer.title")}</span>
              </span>
            </Link>
          </li>
        </ul>
        <div className="g-wrap section-foot">
          <Cta href="/events">{t("programs.all")}</Cta>
        </div>
      </section>

      <StoryBand />

      {/* 6. Latest forum threads as a plain dated list */}
      {posts.length ? (
        <section className="g-wrap home-section latest" data-scene="light" aria-labelledby="latest-h">
          <div className="g-12">
            <h2 id="latest-h" className="t-label latest__label">{t("latest.label")}</h2>
            <ol className="latest__list">
              {posts.map((p) => (
                <li key={p.id}>
                  <Link href={`/forum/p/${p.id}`}>
                    <time dateTime={p.created_at}>{formatDate(p.created_at, locale)}</time>
                    <span className="latest__title">{p.title}</span>
                    <span className="latest__meta">
                      <span>{p.community.name}</span>
                      <span>{t("latest.replies", { n: p.comment_count })}</span>
                    </span>
                  </Link>
                </li>
              ))}
            </ol>
            <div className="latest__foot">
              <Cta href="/forum">{t("latest.all")}</Cta>
            </div>
          </div>
        </section>
      ) : null}

      {/* 7. Join: three glass cards on lake blue, over the logo's contour lines */}
      <section className="join-band lake-field" data-tone="dark" aria-labelledby="join-h">
        <LogoEngraving className="lake-field__lines" />
        <div className="join-band__inner">
          <h2 id="join-h" className="join-band__title">
            {t("join.titleLight")}<b>{t("join.titleBold")}</b>
          </h2>
          <ul className="join-cards">
            <li className="join-card glass glass--dark">
              <div className="join-card__media">
                <Photo id="coan-autumn-lake" sizes="(max-width: 1080px) 92vw, 400px" className="join-card__img" />
              </div>
              <h3>{t("join.participate.title")}</h3>
              <p>{t("join.participate.body")}</p>
              <ul className="join-card__links">
                <li><Link href="/register"><ArrowDot />{t("join.participate.register")}</Link></li>
                <li><Link href="/events"><ArrowDot />{t("join.participate.events")}</Link></li>
                <li><Link href="/mentorship"><ArrowDot />{t("join.participate.mentorship")}</Link></li>
              </ul>
            </li>
            <li className="join-card glass glass--dark">
              <div className="join-card__media">
                <Photo id="toronto-dusk" sizes="(max-width: 1080px) 92vw, 400px" className="join-card__img" />
              </div>
              <h3>{t("join.volunteer.title")}</h3>
              <p>{t("join.volunteer.body")}</p>
              <ul className="join-card__links">
                <li><Link href="/volunteer"><ArrowDot />{t("join.volunteer.cta")}</Link></li>
              </ul>
            </li>
            <li className="join-card glass glass--dark">
              <div className="join-card__media">
                <Photo id="coan-cherry-blossoms" sizes="(max-width: 1080px) 92vw, 400px" className="join-card__img" />
              </div>
              <h3>{t("join.updates.title")}</h3>
              <p>{t("join.updates.body")}</p>
              <ul className="join-card__links">
                <li><a href="#newsletter-email"><ArrowDot />{t("join.updates.cta")}</a></li>
              </ul>
            </li>
          </ul>
        </div>
      </section>

      {/* 8. Book of the month, on warm paper before the footer */}
      <BookOfMonth locale={locale} />
      </div>
    </>
  );
}
