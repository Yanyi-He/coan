import type { ReactNode } from "react";

// All pages live under /[locale]; that layout renders <html>. This root layout only
// exists so that top-level files such as not-found.tsx have a parent.
export default function RootLayout({ children }: { children: ReactNode }) {
  return children;
}
