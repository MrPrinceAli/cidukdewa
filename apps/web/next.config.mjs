/** @type {import('next').NextConfig} */
const rawTarget = process.env.API_PROXY_TARGET || "";
const apiTarget = rawTarget.replace(/\/$/, "");

const nextConfig = {
  reactStrictMode: true,
  // Lets a second local instance (e.g. a preview on another port) use its own
  // build folder instead of clobbering the main dev server's .next.
  distDir: process.env.NEXT_DIST_DIR || ".next",
  // When API_PROXY_TARGET is set, forward API and evidence requests through this
  // Next deployment so the browser sees them as same-origin (first-party cookies,
  // no CORS concerns). When unset, the client calls NEXT_PUBLIC_API_URL directly.
  async rewrites() {
    if (!apiTarget) return [];
    return [
      { source: "/api/:path*", destination: `${apiTarget}/api/:path*` },
      { source: "/evidence/:path*", destination: `${apiTarget}/evidence/:path*` },
    ];
  },
};

export default nextConfig;
