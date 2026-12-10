import type { ReactNode } from "react";

export type BadgeTone =
  | "success"
  | "info"
  | "warning"
  | "danger"
  | "neutral"
  | "dark"
  | "teal";

interface BadgeProps {
  tone?: BadgeTone;
  children: ReactNode;
  dot?: boolean;
  subtle?: boolean;
}

export function Badge({
  tone = "neutral",
  children,
  dot = false,
  subtle = false,
}: BadgeProps) {
  return (
    <span className={`badge badge--${tone}${subtle ? " badge--subtle" : ""}`}>
      {dot ? <span className="badge__dot" aria-hidden="true" /> : null}
      <span>{children}</span>
    </span>
  );
}
