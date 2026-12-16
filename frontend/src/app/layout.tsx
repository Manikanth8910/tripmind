import type { Metadata } from "next";
import localFont from "next/font/local";
import "./globals.css";

const robotoCondensed = localFont({
  src: [
    {
      path: "./fonts/RobotoCondensed-normal.woff2",
      weight: "100 900",
      style: "normal",
    },
    {
      path: "./fonts/RobotoCondensed-italic.woff2",
      weight: "100 900",
      style: "italic",
    },
  ],
  variable: "--font-roboto-condensed",
  display: "swap",
});

const manrope = localFont({
  src: [
    {
      path: "./fonts/Manrope-normal.woff2",
      weight: "300 800",
      style: "normal",
    },
  ],
  variable: "--font-manrope",
  display: "swap",
});

export const metadata: Metadata = {
  title: "TripMind | Curated Travel Intelligence & Living Itinerary Journal",
  description:
    "Don't just plan journeys. Make them work in the real world. Multi-agent travel orchestration powered by Hindsight memory and deterministic feasibility checks.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${robotoCondensed.variable} ${manrope.variable}`}>
      <body className="antialiased bg-[#F8F4EA] text-[#30251F] font-sans font-normal text-[15px] leading-relaxed selection:bg-[#A77B55]/20 selection:text-[#30251F]">
        {children}
      </body>
    </html>
  );
}
