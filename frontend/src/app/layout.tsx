import type { Metadata } from "next";
import "./globals.css";
import { RoleProvider } from "@/lib/role";
import { AppHeader } from "@/components/AppHeader";

export const metadata: Metadata = {
  title: "RE:CRUIT",
  description: "Sàng lọc CV dựa trên bằng chứng có thể kiểm chứng",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="vi">
      <body className="antialiased">
        <RoleProvider>
          <AppHeader />
          <main className="mx-auto max-w-6xl px-4 py-6">{children}</main>
        </RoleProvider>
      </body>
    </html>
  );
}
