/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
  experimental: { workerThreads: true, cpus: 1 },
};

export default nextConfig;
