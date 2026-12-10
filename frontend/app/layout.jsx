import "./globals.css";
import { Providers } from "../components/providers";
import { AppShell } from "../components/app-shell";

export const metadata = {
  title: "Growth Agent · 创作者增长工作台",
  description: "素材、投放、达人与结算的一体化增长工作台",
};

export default function RootLayout({ children }) {
  return (
    <html lang="zh-CN">
      <body>
        <Providers><AppShell>{children}</AppShell></Providers>
      </body>
    </html>
  );
}
