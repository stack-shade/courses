import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "export",
  basePath: "/courses",
  trailingSlash: true,
  images: { unoptimized: true },
  // The content pipeline reads files from the repository at build time.
  outputFileTracingRoot: new URL("../..", import.meta.url).pathname,
};

export default nextConfig;
