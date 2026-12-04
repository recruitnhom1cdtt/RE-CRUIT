import type { Metadata } from "next";
import { Be_Vietnam_Pro } from "next/font/google";
import "./globals.css";
import { RoleProvider } from "@/lib/role";
import { AppFooter, AppHeader } from "@/components/AppHeader";
import { TrialShell } from "@/components/TrialShell";
import { AstryxProviders } from "./providers";

// Self-hosted at build time by next/font (no request to Google from the visitor's browser).
const brandFont = Be_Vietnam_Pro({
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600", "700", "800"],
  variable: "--font-be-vietnam",
  display: "swap",
});

export const metadata: Metadata = {
  title: "RE:CRUIT – Điều phối tuyển dụng bằng AI Agent",
  description: "AI đề xuất, hệ thống kiểm chứng, con người quyết định.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="vi" className={brandFont.variable}>
      <body className="flex min-h-screen flex-col antialiased">
        <AstryxProviders>
          <RoleProvider>
            <AppHeader />
            <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">
              <TrialShell>{children}</TrialShell>
            </main>
            <AppFooter />
          </RoleProvider>
        </AstryxProviders>
      </body>
    </html>
  );
}
