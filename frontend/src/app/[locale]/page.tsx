import { getTranslations, setRequestLocale } from "next-intl/server";

import { LogoEngraving } from "@/components/brand/Logo";
import { BookOfMonth } from "@/components/home/BookOfMonth";
import { HeroSlideshow, type Slide } from "@/components/home/HeroSlideshow";
import { EarthLights } from "@/components/home/EarthLights";
import { ScrollScene } from "@/components/home/ScrollScene";
import { PlantingFeature } from "@/components/events/PlantingFeature";
import { ArrowDot, Cta } from "@/components/ui/Cta";
import { Photo, photoCredit } from "@/components/ui/Photo";
import { HERO_SLIDES, photo, toneBackground } from "@/content/photos";
import { Link } from "@/i18n/navigation";
import { formatDate } from "@/lib/format";
import type { HomePayload } from "@/lib/types";
import { backend } from "@/server/backend";

export const revalidate = 60;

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
  const [t, data] = await Promise.all([getTranslations("home"), loadHome()]);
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
  const work = photoCredit("toronto-autumn", locale, t("hero.photoBy"));
  const pillars = t.raw("pillars.items") as { word: string; body: string }[];

  return (
    <>
      <ScrollScene />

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
          {nextEvent ? (
            <Link href={`/events/${nextEvent.slug}`} className="hero__feature glass glass--dark" data-reveal style={{ ["--i" as string]: 3 }}>
              <span>
                <span className="hero__feature-label">{t("hero.nextEvent")}</span>
                <span className="hero__feature-title">{nextEvent.title}</span>
                <time dateTime={nextEvent.starts_at}>{formatDate(nextEvent.starts_at, locale)}</time>
              </span>
              <Photo id="thousand-islands" sizes="160px" className="hero__feature-img" />
            </Link>
          ) : (
            <Link href="/about" className="hero__feature glass glass--dark" data-reveal style={{ ["--i" as string]: 3 }}>
              <span>
                <span className="hero__feature-label">{t("hero.aboutLabel")}</span>
                <span className="hero__feature-title">{t("hero.aboutTitle")}</span>
              </span>
              <Photo id="coan-planting-volunteers" sizes="160px" className="hero__feature-img" />
            </Link>
          )}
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
            <h2 id="statement" className="t-label">{t("statement.label")}</h2>
            <p className="t-statement">{t("statement.text")}</p>
            <Cta href="/about">{t("statement.cta")}</Cta>
          </div>
        </div>
        <EarthLights className="connect__map" />
      </section>

      {/* 3. Mission in three words, divided by hairlines */}
      <section className="g-wrap pillars-band" data-scene="dark" aria-labelledby="pillars-h">
        <h2 id="pillars-h" className="u-visually-hidden">{t("pillars.title")}</h2>
        <ol className="pillars">
          {pillars.map((p, i) => (
            <li key={p.word}>
              <span className="pillars__num" aria-hidden="true">0{i + 1}</span>
              <span className="pillars__word">{p.word}</span>
              <p>{p.body}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* 4. What we do: two link lists beside a photograph that bleeds to the edge */}
      <section className="home-section work" data-scene="light" aria-labelledby="work-h">
        <div className="g-wrap g-12">
          <div className="work__lists">
            <h2 id="work-h" className="t-label work__label">{t("work.label")}</h2>
            <div className="work__col">
              <h3 className="t-h2">{t("work.info.title")}</h3>
              <ul className="link-list">
                <li><Link href="/assistant">{t("work.info.assistant")}</Link></li>
                <li><Link href="/forum">{t("work.info.forum")}</Link></li>
                <li><Link href="/stories">{t("work.info.stories")}</Link></li>
                <li><Link href="/employment">{t("work.info.how")}</Link></li>
              </ul>
            </div>
            <div className="work__col">
              <h3 className="t-h2">{t("work.act.title")}</h3>
              <ul className="link-list">
                <li><Link href="/events">{t("work.act.events")}</Link></li>
                <li><Link href="/events/new">{t("work.act.propose")}</Link></li>
                <li><Link href="/mentorship">{t("work.act.mentorship")}</Link></li>
                <li><Link href="/volunteer">{t("work.act.volunteer")}</Link></li>
                <li><Link href="/shop">{t("work.act.shop")}</Link></li>
              </ul>
            </div>
          </div>
          <figure className="work__figure">
            <Photo id="toronto-autumn" sizes="(max-width: 900px) 100vw, 50vw" alt={work.caption} />
            <figcaption>
              {work.caption}
              <span>{work.credit}</span>
            </figcaption>
          </figure>
        </div>
      </section>


      {/* 5. Programs: a mixed grid of photo and tinted glass cards over a dot grid and soft light */}
      <section className="home-section programs" data-scene="mist" aria-labelledby="programs-h">
        <div className="g-wrap">
          <div className="section-intro">
            <h2 id="programs-h" className="t-label">{t("programs.label")}</h2>
            <p className="t-statement">{t("programs.lead")}</p>
          </div>
        </div>
        <div className="g-wrap cards">
          <Link href={nextEvent ? `/events/${nextEvent.slug}` : "/events"} className="card card--photo card--wide">
            <Photo id="thousand-islands" sizes="(max-width: 900px) 100vw, 50vw" className="card__bg" />
            {nextEvent ? <time className="card__date" dateTime={nextEvent.starts_at}>{formatDate(nextEvent.starts_at, locale, { weekday: "long" })}</time> : null}
            <span className="card__glass">
              <span className="card__title">{nextEvent?.title ?? t("programs.events.fallback")}</span>
              <span className="card__tags"><span className="tag">{t("programs.events.tag")}</span>{nextEvent ? <span className="tag">{nextEvent.is_online ? t("programs.online") : nextEvent.city}</span> : null}</span>
            </span>
          </Link>
          <Link href="/employment" className="card card--slate">
            <span className="card__title">{t("programs.employment.title")}</span>
            <Photo id="toronto-financial-district" sizes="200px" className="card__thumb" />
            <span className="card__tags"><span className="tag">{t("programs.employment.tag")}</span></span>
          </Link>
          <Link href="/assistant" className="card card--red">
            <span className="card__title">{t("programs.assistant.title")}</span>
            <Photo id="parliament-hill-river" sizes="200px" className="card__thumb" />
            <span className="card__tags"><span className="tag">{t("programs.assistant.tag")}</span></span>
          </Link>
          <Link href="/mentorship" className="card card--ink">
            <span className="card__title">{t("programs.mentorship.title")}</span>
            <Photo id="algonquin-sunset" sizes="200px" className="card__thumb" />
            <span className="card__tags"><span className="tag">{t("programs.mentorship.tag")}</span></span>
          </Link>
          <Link href={hotPost ? `/forum/p/${hotPost.id}` : "/forum"} className="card card--lake">
            {hotPost ? <time className="card__date" dateTime={hotPost.created_at}>{formatDate(hotPost.created_at, locale)}</time> : null}
            <span className="card__title">{hotPost?.title ?? t("programs.forum.fallback")}</span>
            <Photo id="toronto-islands" sizes="200px" className="card__thumb" />
            <span className="card__tags"><span className="tag">{t("programs.forum.tag")}</span>{hotPost ? <span className="tag">{hotPost.community.name}</span> : null}</span>
          </Link>
          <Link href="/volunteer" className="card card--photo card--wide">
            <Photo id="chikanishing" sizes="(max-width: 900px) 100vw, 50vw" className="card__bg" />
            <span className="card__glass">
              <span className="card__title">{t("programs.volunteer.title")}</span>
              <span className="card__tags"><span className="tag">{t("programs.volunteer.tag")}</span></span>
            </span>
          </Link>
        </div>
        <div className="g-wrap section-foot">
          <Cta href="/events">{t("programs.all")}</Cta>
        </div>
      </section>

      <PlantingFeature home />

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
          <p className="join-band__lead">{t("join.lead")}</p>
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
