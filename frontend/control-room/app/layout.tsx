import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AgentOS Control Room",
  description: "Enterprise agent fleet management and observability",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="bg-gray-950 text-white antialiased">
        <nav className="border-b border-gray-800 px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <span className="text-xl font-bold text-blue-400">AgentOS</span>
            <span className="text-sm text-gray-500">Control Room</span>
          </div>
          <div className="flex gap-4 text-sm">
            <a href="/" className="hover:text-blue-400 transition-colors">Dashboard</a>
            <a href="/hitl" className="hover:text-blue-400 transition-colors">HITL Queue</a>
          </div>
        </nav>
        <div className="max-w-7xl mx-auto">{children}</div>
      </body>
    </html>
  );
}
