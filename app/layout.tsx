import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "VoltPath AI EV Route Planner",
  description: "AI-assisted EV route planning and charging optimization."
};

export default function RootLayout({
  children
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
