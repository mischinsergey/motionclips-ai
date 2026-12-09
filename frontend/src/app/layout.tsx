import type { Metadata } from "next";

import { Providers } from "@/lib/providers";

import "./globals.css";

export const metadata: Metadata = {
  title: "MotionClips AI",
  description: "Long videos turned into edited short clips: cut pauses, punch-ins, animated captions.",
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
