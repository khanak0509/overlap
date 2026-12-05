import type { NextConfig } from "next";

const config: NextConfig = {
  reactStrictMode: true,
  output: process.env.NEXT_OUTPUT === "export" ? "export" : undefined,
  distDir: process.env.NEXT_OUTPUT === "export" ? ".next-demo" : ".next",
  images: { unoptimized: true },
  agentRules: false,
  devIndicators: false,
  experimental: { agentUpgrade: false },
} as NextConfig;

export default config;
