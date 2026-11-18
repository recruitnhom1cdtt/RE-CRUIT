"use client";

import Link from "next/link";
import { LinkProvider } from "@astryxdesign/core/Link";
import { Theme } from "@astryxdesign/core/theme";
import { neutralTheme } from "@astryxdesign/theme-neutral/built";

/** Astryx theme (built theme: no hydration flash in SSR) + Next.js links for Astryx <Link>. */
export function AstryxProviders({ children }: { children: React.ReactNode }) {
  return (
    <Theme theme={neutralTheme} mode="system">
      <LinkProvider component={Link}>{children}</LinkProvider>
    </Theme>
  );
}
