"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";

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

/**
 * Refetch the session when the calling component unmounts. Auth forms unmount only after their
 * server action has set the session cookie and redirected, so the refetch sees the new session.
 */
export function useRefreshSessionOnLeave() {
  const client = useQueryClient();
  useEffect(() => () => void client.invalidateQueries({ queryKey: SESSION_KEY }), [client]);
}

/** Show the visitor as signed out at once while the logout action runs. */
export function useClearSession() {
  const client = useQueryClient();
  return () => {
    client.setQueryData(SESSION_KEY, null);
    client.removeQueries({ queryKey: ["unread"] });
  };
}
