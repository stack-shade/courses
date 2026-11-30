import type { Metadata, Viewport } from "next";
import Script from "next/script";
// globals.css must load first: it declares the cascade-layer order.
import "./globals.css";
import { Providers } from "./providers";
import { SITE, absoluteUrl } from "@/lib/site";

export const metadata: Metadata = {
  metadataBase: new URL(SITE.url + "/"),
  title: {
    default: "StackShade Courses — structured engineering courses",
    template: "%s | StackShade Courses",
  },
  description: SITE.description,
  applicationName: SITE.name,
  authors: [{ name: "StackShade", url: SITE.mainSite }],
  creator: "StackShade",
  publisher: "StackShade",
  alternates: { canonical: absoluteUrl("/") },
  icons: { icon: [{ url: "/courses/favicon.svg", type: "image/svg+xml" }] },
  openGraph: {
    type: "website",
    siteName: SITE.name,
    title: "StackShade Courses",
    description: SITE.description,
    url: absoluteUrl("/"),
    locale: "en_US",
    images: [{ url: absoluteUrl("/og-image.png"), width: 1200, height: 630, alt: "StackShade Courses" }],
  },
  twitter: { card: "summary_large_image", title: "StackShade Courses", description: SITE.description },
  robots: { index: true, follow: true },
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f1f1f1" },
    { media: "(prefers-color-scheme: dark)", color: "#1b1b1b" },
  ],
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <link rel="alternate" type="text/plain" href="/courses/llms.txt" title="LLM-readable course index" />
        <Script id="stackshade-theme-init" strategy="beforeInteractive">
          {`try{const s=localStorage.getItem("stackshade-theme");const d=s?s==="dark":window.matchMedia("(prefers-color-scheme: dark)").matches;document.documentElement.dataset.theme=d?"dark":"light";document.documentElement.classList.toggle("dark",d)}catch(e){}`}
        </Script>
      </head>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
