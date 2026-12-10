"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";

import data from "@/content/canada.json";
import { text } from "@/content/resources";
import { Link } from "@/i18n/navigation";

export function CanadaCommunityMap() {
  const locale = useLocale();
  const t = useTranslations("communityMap");
  const [selected, setSelected] = useState("ON");
  const [search, setSearch] = useState("");
  const [zoom, setZoom] = useState(1);
  const region = data.regions.find((r) => r.code === selected)!;
  const populationShare = region.count / data.national;
  const number = (value: number) => new Intl.NumberFormat(locale === "zh" ? "zh-CN" : "en-CA").format(value);
  const compact = (value: number) => new Intl.NumberFormat(locale === "zh" ? "zh-CN" : "en-CA", { notation: "compact", maximumFractionDigits: 1 }).format(value);
  const q = search.trim().toLocaleLowerCase();
  const matches = data.regions.filter((r) => !q || [r.code, r.name.en, r.name.zh].some((s) => s.toLocaleLowerCase().includes(q)));
  const choose = (code: string) => setSelected(code);
  const cx = zoom > 1 ? region.x : 500;
  const cy = zoom > 1 ? region.y : 340;

  return (
    <section className="community-atlas" aria-labelledby="community-map-title" data-scroll-story>
      <div className="atlas-head">
        <div><h2 id="community-map-title">{t("title")}</h2><p>{t("lead")}</p></div>
        <div className="atlas-stat"><strong>{compact(data.national)}</strong><span>{t("population")}</span></div>
        <div className="atlas-stat"><strong>{data.regions.length}</strong><span>{t("regions")}</span></div>
        <div className="atlas-stat"><strong>{data.year}</strong><span>{t("census")}</span></div>
      </div>
      <div className="atlas-tools">
        <div><label htmlFor="atlas-region">{t("explore")}</label>
          <select id="atlas-region" value={matches.some((r) => r.code === selected) ? selected : ""} onChange={(e) => choose(e.target.value)}>
            <option value="" disabled>{t("choose")}</option>
            {matches.map((r) => <option value={r.code} key={r.code}>{text(r.name, locale)}</option>)}
          </select>
        </div>
        <div><label htmlFor="atlas-search">{t("search")}</label><input id="atlas-search" type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder={t("searchHint")} /></div>
      </div>
      {!matches.length ? <p className="atlas-no-results" role="status">{t("noResults")}</p> : null}
      <div className="atlas-body">
        <div className="atlas-canvas">
          {/* Small provinces are small targets; the table below offers every province as a full-size button */}
          <svg viewBox="0 0 1000 680" role="group" aria-label={t("mapLabel")} data-equivalent-control>
            <title>{t("mapLabel")}</title>
            <desc>{t("mapDescription")}</desc>
            <g transform={`translate(500 340) scale(${zoom}) translate(${-cx} ${-cy})`}>
              {data.regions.map((r) => <path key={r.code} d={r.path} className={`atlas-region${r.code === selected ? " atlas-region--selected" : ""}`} fillRule="evenodd" />)}
              {[...matches].sort((a, b) => b.count - a.count).map((r) => {
                const radius = Math.max(9, Math.sqrt(r.count / 820245) * 64);
                return <g key={r.code} role="button" tabIndex={0} aria-pressed={r.code === selected}
                  aria-label={t("regionValue", { region: text(r.name, locale), count: number(r.count) })}
                  className={`atlas-bubble${r.code === selected ? " atlas-bubble--selected" : ""}`}
                  onClick={() => choose(r.code)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); choose(r.code); } }}>
                  <title>{`${text(r.name, locale)}: ${number(r.count)}`}</title>
                  <circle cx={r.x} cy={r.y} r={Math.max(radius, 18)} fill="transparent" />
                  <circle className="atlas-bubble__fill" cx={r.x} cy={r.y} r={radius} />
                  {radius > 18 ? <text x={r.x} y={r.y + 5} textAnchor="middle" className="atlas-bubble__number" aria-hidden="true">{compact(r.count)}</text> : null}
                  <text x={r.x} y={r.y + radius + 17} textAnchor="middle" className="atlas-bubble__name" aria-hidden="true">{r.code}</text>
                </g>;
              })}
            </g>
          </svg>
          <div className="atlas-zoom" role="group" aria-label={t("zoom")}>
            <button type="button" onClick={() => setZoom((z) => Math.min(2.5, z + .25))} disabled={zoom >= 2.5} aria-label={t("zoomIn")}>+</button>
            <button type="button" onClick={() => setZoom((z) => Math.max(1, z - .25))} disabled={zoom <= 1} aria-label={t("zoomOut")}>−</button>
            <button type="button" onClick={() => { setZoom(1); setSearch(""); }} aria-label={t("reset")}>{Math.round(zoom * 100)}%</button>
          </div>
          <p className="atlas-legend"><span aria-hidden="true" />{t("legend")}</p>
        </div>
        <aside className="atlas-detail" aria-live="polite" aria-atomic="true">
          <p className="atlas-detail__code">{region.code} · {data.year}</p>
          <h3>{text(region.name, locale)}</h3>
          <strong>{number(region.count)}</strong>
          <p>{t("population")}</p>
          <p className="atlas-detail__share">{t("share", { share: new Intl.NumberFormat(locale === "zh" ? "zh-CN" : "en-CA", { style: "percent", maximumFractionDigits: populationShare < .001 ? 3 : 1 }).format(populationShare) })}</p>
          <p className="atlas-detail__invitation">{t("invitation")}</p>
          <Link className="c-btn c-btn--action" href="/mentorship/people?role=mentor">{t("findMentor")}</Link>
        </aside>
      </div>
      <div className="atlas-foot">
        <p>{t("definition")}</p>
        <p><a href={data.source} target="_blank" rel="noopener noreferrer">{t("source")}</a> · <a href="https://www.naturalearthdata.com/about/terms-of-use/" target="_blank" rel="noopener noreferrer">Natural Earth</a></p>
        <details><summary>{t("table")}</summary><div className="atlas-table-wrap"><table><thead><tr><th scope="col">{t("province")}</th><th scope="col">{t("population")}</th></tr></thead><tbody>{matches.map((r) => <tr key={r.code}><th scope="row"><button type="button" onClick={() => choose(r.code)} aria-pressed={selected === r.code}>{text(r.name, locale)}</button></th><td>{number(r.count)}</td></tr>)}</tbody></table></div></details>
      </div>
    </section>
  );
}
