import type { Metadata } from "next";
import "./globals.css";
import "./meadow.css";
import Nav from "@/components/Nav";
import { LanguageProvider, LocalizedText } from "@/lib/language";
import { ThemeProvider } from "@/lib/theme-context";
import { themeStorageKey } from "@/lib/theme";

export const metadata: Metadata = {
  title: "Học tiếng Anh trực tuyến — Nhóm 05",
  description: "Hệ thống học tiếng Anh cho học sinh THCS và THPT",
};

const themeScript = `(function(){try{var s=localStorage.getItem(${JSON.stringify(themeStorageKey)}),t=s==="light"||s==="dark"?s:(matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light");document.documentElement.dataset.theme=t}catch(e){}})()`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="vi" data-theme="light" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body>
        <ThemeProvider>
          <LanguageProvider>
            <Nav />
            <main className="container">{children}</main>
            <footer className="foot">
              <LocalizedText message="Nhóm 05 — Đồ án tích hợp hệ thống" />
            </footer>
          </LanguageProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
