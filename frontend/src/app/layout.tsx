import type { Metadata } from "next";

import { Providers } from "@/lib/providers";

import "./globals.css";

export const metadata: Metadata = {
  title: "MotionClips AI",
  description: "Short clips from long videos and honest product ads, in one workspace.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-canvas">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
