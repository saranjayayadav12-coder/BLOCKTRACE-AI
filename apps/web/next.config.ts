import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  transpilePackages: ["@blocktrace/shared-types", "@blocktrace/ui"],
};

export default nextConfig;
