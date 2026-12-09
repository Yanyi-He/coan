import { notFound } from "next/navigation";

/** Any unknown path under a locale renders the branded not-found page inside the site layout. */
export default function UnknownPage() {
  notFound();
}
