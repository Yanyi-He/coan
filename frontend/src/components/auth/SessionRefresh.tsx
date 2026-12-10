"use client";

import { useEffect } from "react";

import { useRefreshSession } from "@/lib/useSession";

/** Refetches the session once on mount, for pages that change it on the server (email verification). */
export function SessionRefresh() {
  const refresh = useRefreshSession();
  useEffect(() => {
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once per page view
  }, []);
  return null;
}
