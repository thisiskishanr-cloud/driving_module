import type { Metadata } from "next";
import "./globals.css";
import { Shell } from "@/components/Shell";
import { AuthProvider } from "@/lib/auth";

export const metadata: Metadata = {
  title: "FirstGear",
  description: "Driving school management",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body>
        <AuthProvider>
          <Shell>{children}</Shell>
        </AuthProvider>
      </body>
    </html>
  );
}
