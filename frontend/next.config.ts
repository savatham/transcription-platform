import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Emits a self-contained server so the production image needs no node_modules install.
  output: "standalone",
  // In development, Next.js would print the arguments of every call: names, emails, transcripts.
  logging: { serverFunctions: false },
};

export default nextConfig;
