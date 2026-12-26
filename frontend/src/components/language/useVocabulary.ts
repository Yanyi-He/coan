"use client";

import { useEffect, useRef, useState } from "react";

import { api } from "@/lib/api";
import { merge, replay, type Review } from "@/lib/vocabulary";

const root = "coan.words.sde.v1.";
const guest = root + "guest";

function read(key: string): Review[] {
  const data = JSON.parse(localStorage.getItem(key) ?? "[]");
  return Array.isArray(data) ? merge(data) : [];
}

function save(key: string, events: Review[]) {
  localStorage.setItem(key, JSON.stringify(events));
}

/** Guest reviews are claimed once, before network I/O. Never mix two signed-in caches.
 * A write that arrives during a POST stays pending until the server echoes its UUID. */
export function useVocabulary(user: number | null) {
  const key = user === null ? guest : root + user;
  const [events, show] = useState<Review[] | null>(null);
  const [state, status] = useState<"guest" | "syncing" | "synced" | "offline" | "storage">(
    user === null ? "guest" : "syncing",
  );
  const confirmed = useRef<{ key: string; events: Review[] } | null>(null);
  const [version, refresh] = useState(0);
  const retry = () => {
    confirmed.current = null;
    refresh((v) => v + 1);
  };
  useEffect(() => {
    let stale = false;
    function storage(e: StorageEvent) {
      if (e.key === key) retry();
    }
    window.addEventListener("online", retry);
    window.addEventListener("storage", storage);
    async function sync() {
      try {
        if (user !== null && localStorage.getItem(guest)) {
          save(key, merge(read(key), read(guest)));
          localStorage.removeItem(guest);
        }
        const local = read(key);
        show(local);
        if (user === null) return;
        status("syncing");
        const path = "/language/words?member=" + user;
        // Fetch full history on entry or reconnect. Each subsequent batch only
        // needs the server's authoritative history for the words it changed.
        let remote = confirmed.current?.key === key
          ? confirmed.current.events
          : await api<Review[]>(path, { cache: "no-store" });
        if (stale) return;
        const ids = new Set(remote.map((v) => v.word + v.event_id));
        const pending = local.filter((v) => !ids.has(v.word + v.event_id));
        while (pending.length && !stale) {
          const batch = pending.splice(0, 250);
          const changed = new Set(batch.map((e) => e.word));
          const updates = replay([...remote.filter((e) => changed.has(e.word)), ...batch]);
          const cards = Array.from(updates, ([word, card]) => ({ word, ...card }));
          const echo = await api<Review[]>(path + "&changed=1", { method: "POST", json: { events: batch, cards } });
          remote = merge(remote, echo);
        }
        if (stale) return;
        confirmed.current = { key, events: remote };
        const latest = merge(read(key), remote);
        if (JSON.stringify(latest) !== localStorage.getItem(key)) save(key, latest);
        status("synced");
        show(latest);
      } catch {
        if (!stale) {
          status("offline");
          show((old) => old ?? []);
        }
      }
    }
    void sync();
    return () => {
      stale = true;
      window.removeEventListener("online", retry);
      window.removeEventListener("storage", storage);
    };
  }, [user, key, version]);

  function record(event: Review) {
    try {
      const next = merge(read(key), events ?? [], [event]);
      save(key, next);
      show(next);
      if (user !== null) refresh((v) => v + 1);
      return true;
    } catch {
      status("storage");
      return false;
    }
  }
  return { events, state, record, retry };
}
