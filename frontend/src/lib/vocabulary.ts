import { createEmptyCard, fsrs, type Card, type Grade } from "ts-fsrs";

import entries from "@/content/words.json";

export type Mode = "meaning" | "spelling";
export type Review = { word: string; mode: Mode; rating: Grade; at: string; event_id: string };
const scheduler = fsrs({ enable_fuzz: false });
const words = new Map(entries.map((e) => [e.word, e.topic]));
export const topics = [...new Set(words.values())];

export function spelling(text: string) {
  return text.trim().toLowerCase().replace(/\s+/g, " ").replace(/[‐‑–]/g, "-");
}

export function audioPath(word: string, accent: "uk" | "us") {
  return "/words/" + accent + "/" + word.toLowerCase().replaceAll(" ", "-") + ".mp3";
}

export function merge(...groups: Review[][]) {
  const unique = new Map<string, Review>();
  for (const item of groups.flat()) {
    if (
      !item ||
      !words.has(item.word) ||
      ![1, 2, 3, 4].includes(item.rating) ||
      !["meaning", "spelling"].includes(item.mode) ||
      !Number.isFinite(Date.parse(item.at)) ||
      typeof item.event_id !== "string"
    )
      continue;
    unique.set(item.word + ":" + item.event_id, item);
  }
  return Array.from(unique.values()).sort(
    (a, b) => Date.parse(a.at) - Date.parse(b.at) || (a.event_id < b.event_id ? -1 : a.event_id > b.event_id ? 1 : 0),
  );
}

export function replay(reviews: Review[]) {
  const cards = new Map<string, Card>();
  for (const event of merge(reviews)) {
    const date = new Date(event.at);
    const card = cards.get(event.word) ?? createEmptyCard<Card>(date);
    cards.set(event.word, scheduler.next(card, date, event.rating).card);
  }
  return cards;
}

export function schedule(cards: Map<string, Card>, now: number, topic = "all") {
  const deck = topic === "all" ? entries : entries.filter((e) => e.topic === topic);
  const learned = deck
    .filter((e) => cards.has(e.word))
    .sort((a, b) => cards.get(a.word)!.due.getTime() - cards.get(b.word)!.due.getTime());
  const due = learned.filter((e) => cards.get(e.word)!.due.getTime() <= now);
  const fresh = deck.filter((e) => !cards.has(e.word));
  return { total: deck.length, studied: learned.length, next: due[0] ?? fresh[0], due: due.length, fresh: fresh.length, upcoming: learned[0] };
}

export function answers(word: string) {
  const topic = words.get(word);
  const pool = entries.filter((e) => e.topic === topic && e.word !== word).map((e) => e.word);
  if (pool.length < 3) throw new Error("Missing practice choices");
  const options = [word];
  while (options.length < 4) options.push(pool.splice(Math.floor(Math.random() * pool.length), 1)[0]!);
  for (let i = 3; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [options[i], options[j]] = [options[j]!, options[i]!];
  }
  return options;
}
