import type { NextConfig } from "next";

// FastAPI backend. The browser only ever talks to Next.js at /api/*, which is
// forwarded here, so cookies stay first-party and no CORS setup is needed.
const API_URL = process.env.API_INTERNAL_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  // The AI suggestion can take up to a minute (the backend gives the model 60 s). Next.js forwards /api/* and gives up
  // after 30 s by default, which showed "Something went wrong" while the backend was still working.
  //
  // Next.js also holds only the first 10 MB of a request body while it forwards it. The evidence files are allowed up
  // to 25 MB (audio) and 50 MB (video), and anything bigger than 10 MB hung for the whole timeout and then failed with
  // a server error. 55 MB covers the biggest allowed file plus the form around it; the backend still refuses a file
  // that is too big for its kind, with a clear message.
  experimental: { proxyTimeout: 90_000, proxyClientMaxBodySize: "55mb" },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async redirects() {
    // The complainant's complaints and suggestions now live in the tabs of My activity. Old links still work, and an
    // ?id= in them is passed on, so the same item opens. (A page that read ?id= to redirect could not be prerendered.)
    return [
      { source: "/cp/complaints", destination: "/cp/activity?tab=complaints", permanent: false },
      { source: "/cp/suggestions", destination: "/cp/activity?tab=suggestions", permanent: false },
    ];
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
  },
  async headers() {
    // Signed-in pages must never be kept by the browser or its back/forward
    // cache, so Back after logging out cannot show them again.
    return [
      {
        source: "/:area(l1|l2|l3|admin|is|cp)/:path*",
        headers: [{ key: "Cache-Control", value: "no-store" }],
      },
    ];
  },
};

export default nextConfig;
