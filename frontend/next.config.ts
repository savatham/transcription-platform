import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Emits a self-contained server so the production image needs no node_modules install.
  output: "standalone",
};

export default nextConfig;
