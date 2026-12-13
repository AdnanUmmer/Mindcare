import type { NextConfig } from "next";

// Django serves the API. The browser only ever talks to this origin, so the session
// and CSRF cookies stay first-party and the backend never needs CORS.
const API_ORIGIN = process.env.API_ORIGIN ?? "http://127.0.0.1:8000";

const securityHeaders = [
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  // Never leak a page URL (which can name a doctor or a screen) to other sites.
  { key: "Referrer-Policy", value: "no-referrer" },
  // payment is allowed for Razorpay Checkout (UPI and card wallets use it).
  {
    key: "Permissions-Policy",
    value: 'camera=(), microphone=(), geolocation=(), payment=(self "https://api.razorpay.com")',
  },
];

const nextConfig: NextConfig = {
  // Self-contained server for the Docker image (frontend/Dockerfile).
  output: "standalone",
  cacheComponents: true,
  partialPrefetching: true,
  poweredByHeader: false,
  // Built into browser code too, so client components (the booking panel) know a demo
  // site's bookings are confirmed without payment. Set at build time (frontend/Dockerfile).
  env: { DEMO_MODE: process.env.DEMO_MODE === "true" ? "true" : "false" },
  // Django URLs end in "/". Next's default would redirect them to the slash-less form.
  skipTrailingSlashRedirect: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    // ":path*" doesn't capture a trailing slash, so keep it with its own rule.
    // Without this Django's APPEND_SLASH redirect and this rewrite loop forever.
    return [
      { source: "/api/:path*/", destination: `${API_ORIGIN}/api/:path*/` },
      { source: "/api/:path*", destination: `${API_ORIGIN}/api/:path*` },
    ];
  },
  async headers() {
    return [
      { source: "/:path*", headers: securityHeaders },
      // The session room needs the camera and microphone for 100ms video. Everywhere
      // else they stay switched off. (Later rules override earlier ones for this key.)
      {
        source: "/session/:path*",
        headers: [
          {
            key: "Permissions-Policy",
            value:
              'camera=(self), microphone=(self), geolocation=(), payment=(self "https://api.razorpay.com")',
          },
        ],
      },
    ];
  },
  async redirects() {
    // The doctor directory moved to public pages (decision of 2026-11-28).
    return [
      { source: "/client/search", destination: "/doctors", permanent: true },
      { source: "/client/doctors/:id", destination: "/doctors/:id", permanent: true },
    ];
  },
};

export default nextConfig;
