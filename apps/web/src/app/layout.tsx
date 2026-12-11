import type { Metadata } from "next";
import "./globals.css";
import { AppShell } from "@/components/AppShell";

export const metadata: Metadata = {
  title: "RadScribe — Non-SaMD Radiology Workflow & Dictation Platform",
  description:
    "Real-Time 2x2 Viewport Marking Capture, Longitudinal Prior Indexing & Structured Dictation (Strictly Non-SaMD)",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-slate-950 text-slate-100 antialiased">
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
