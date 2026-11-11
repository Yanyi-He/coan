import { initials } from "@/lib/format";

export function Avatar({
  name,
  src,
  size = "md",
}: {
  name: string;
  src?: string | null;
  size?: "sm" | "md" | "lg";
}) {
  const cls = size === "md" ? "c-avatar" : `c-avatar c-avatar--${size}`;
  return (
    <span className={cls} aria-hidden="true">
      {src ? <img src={src} alt="" loading="lazy" /> : initials(name)}
    </span>
  );
}
