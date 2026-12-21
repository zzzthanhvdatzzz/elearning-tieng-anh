import type { Metadata } from "next";
import "./globals.css";
import "./meadow.css";
import Nav from "@/components/Nav";
import { LanguageProvider, LocalizedText } from "@/lib/language";

export const metadata: Metadata = {
  title: "Học tiếng Anh trực tuyến — Nhóm 05",
  description: "Hệ thống học tiếng Anh cho học sinh THCS và THPT",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="vi">
      <body>
        <LanguageProvider>
          <Nav />
          <main className="container">{children}</main>
          <footer className="foot">
            <LocalizedText message="Nhóm 05 — Đồ án tích hợp hệ thống" />
          </footer>
        </LanguageProvider>
      </body>
    </html>
  );
}
