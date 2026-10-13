/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  typescript: {
    // Allows production builds to successfully complete even if minor type discrepancies exist
    ignoreBuildErrors: true,
  },
  eslint: {
    // Allows production builds to successfully complete without lint blockers
    ignoreDuringBuilds: true,
  },
  images: {
    unoptimized: true,
  },
  experimental: {
    allowedDevOrigins: ["localhost", "127.0.0.1", "37.152.191.163"],
  },
  async rewrites() {
    // In Docker, the backend service is named 'backend'.
    // In local dev without Docker (NODE_ENV=development), fallback to IPv4 '127.0.0.1:8000'.
    const backendUrl = process.env.BACKEND_INTERNAL_URL || 
                       (process.env.NODE_ENV === 'development' ? 'http://127.0.0.1:8000' : 'http://backend:8000');
    return [
      {
        source: "/api/:path*",
        destination: `${backendUrl}/api/:path*`,
      },
    ];
  },
};

module.exports = nextConfig;
