import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "InternIQ — Company & Internship Verification Engine",
  description:
    "Verify whether an internship or company is genuine by analyzing domain health, MCA/CIN, MSME/Udyam, LinkedIn presence, physical office, and scam red flags.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased selection:bg-teal-500/20 selection:text-teal-900">
        {children}
      </body>
    </html>
  );
}
