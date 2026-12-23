import type { NextConfig } from "next";

const backendUrl = process.env.BACKEND_URL?.trim();
const backend = backendUrl ? new URL(backendUrl) : undefined;
if (backend) {
  const localHttp = backend.protocol === "http:" && ["localhost", "127.0.0.1", "[::1]"].includes(backend.hostname);
  if ((!localHttp && backend.protocol !== "https:") || backend.pathname !== "/" ||
    backend.username || backend.password || backend.search || backend.hash) {
    throw new Error("BACKEND_URL must be an HTTPS origin (HTTP is allowed on loopback for local tests).");
  }
}

const nextConfig: NextConfig = {
  output: process.env.NEXT_BUILD_STANDALONE === "1" ? "standalone" : undefined,
  cacheComponents: true,
  partialPrefetching: true,
  ...((backend || process.env.VERCEL) && {
    env: {
      NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL ?? "",
      NEXT_PUBLIC_DIRECT_MEDIA_UPLOAD: process.env.AWS_ENDPOINT_URL_S3 ? "1" : "0",
    },
  }),
  ...(backend && {
    async rewrites() {
      return ["api", "audio", "static"].map((prefix) => ({
        source: `/${prefix}/:path*`,
        destination: `${backend.origin}/${prefix}/:path*`,
      }));
    },
  }),
};

export default nextConfig;
