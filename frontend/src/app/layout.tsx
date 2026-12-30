import type { Metadata, Viewport } from "next";
import { Figtree, Noto_Sans, Noto_Sans_Bengali, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { PatientProvider } from "@/context/PatientContext";
import { AppShell } from "@/components/AppShell";

const figtree = Figtree({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-figtree",
  display: "swap",
});

const notoSans = Noto_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-noto-sans",
  display: "swap",
});

const notoBengali = Noto_Sans_Bengali({
  subsets: ["bengali"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-noto-bengali",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-jetbrains-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "MedTrust — Personal Health & Medication Companion",
  description:
    "Verify prescriptions, follow peak-effectiveness daily medication schedules, understand lab reports calmly, check drug safety, and prepare for doctor visits.",
  manifest: "/manifest.json",
  icons: { icon: "/icon.svg", apple: "/icon.svg" },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#170C2B",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${figtree.variable} ${notoSans.variable} ${notoBengali.variable} ${jetbrainsMono.variable}`}
    >
      <body>
        <PatientProvider>
          <AppShell>{children}</AppShell>
        </PatientProvider>
      </body>
    </html>
  );
}
