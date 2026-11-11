"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";

import type { Me } from "./types";

export const SESSION_KEY = ["session"] as const;

export function useSession() {
  const query = useQuery({
    queryKey: SESSION_KEY,
    queryFn: async () => {
      const res = await fetch("/api/session?fresh=1", { cache: "no-store" });
      return ((await res.json()) as { user: Me | null }).user;
    },
    staleTime: 60_000,
  });
  return { user: query.data ?? null, loading: query.isPending };
}

/** Call after actions that change points or profile so the header updates. */
export function useRefreshSession() {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: SESSION_KEY });
}
