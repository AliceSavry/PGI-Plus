/** @type {import('next').NextConfig} */
const nextConfig = {
  basePath: process.env.NEXT_PUBLIC_PROJET_PLUS_BASE || "",
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
  experimental: { workerThreads: true, cpus: 1 },
};

export default nextConfig;
