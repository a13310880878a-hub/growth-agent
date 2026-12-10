/** @type {import('next').NextConfig} */
const backendUrl = (process.env.API_SERVER_URL || "http://localhost:8000").replace(/\/$/, "");

const nextConfig = {
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backendUrl}/api/:path*` }];
  },
};
export default nextConfig;
