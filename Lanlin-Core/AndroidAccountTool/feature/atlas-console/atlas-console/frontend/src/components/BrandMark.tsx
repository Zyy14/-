import type { SVGProps } from "react";

export function BrandMark(props: SVGProps<SVGSVGElement>) {
  return (
    <svg
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      focusable="false"
      {...props}
    >
      <circle cx="16" cy="16" r="14.5" stroke="currentColor" strokeWidth="1" />
      <path
        d="M16 7.5V24.5M8.4 11.9L23.6 20.1M8.4 20.1L23.6 11.9"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
      />
      <circle cx="16" cy="16" r="2.1" fill="currentColor" />
    </svg>
  );
}
