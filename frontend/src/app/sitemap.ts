import type { MetadataRoute } from "next";

const PATHS = ["", "/forum", "/events", "/assistant", "/assistant/how-it-works", "/mentorship", "/mentorship/people", "/shop", "/stories", "/about", "/volunteer", "/credits"];

export default function sitemap(): MetadataRoute.Sitemap {
  const base = process.env.SITE_URL ?? "http://localhost:3000";
  return PATHS.map((p) => ({
    url: `${base}/zh${p}`,
    changeFrequency: "daily",
    alternates: { languages: { "zh-CN": `${base}/zh${p}`, en: `${base}/en${p}` } },
  }));
}
