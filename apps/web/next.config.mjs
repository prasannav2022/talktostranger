const api = process.env.MATCH_API || "http://127.0.0.1:8000";
const staticSite = process.env.VT_STATIC_EXPORT === "1";
export default {
  experimental: {
    workerThreads: true,
    webpackBuildWorker: false,
    useTypeScriptCli: false,
    cpus: 2,
  },
  outputFileTracingRoot: process.cwd(),
  poweredByHeader: false,
  devIndicators: false,
  ...(staticSite
    ? { output: "export" }
    : {
        async rewrites() {
          if (process.env.PUBLIC_EDGE === "1") return [];
          return [{ source: "/api/:path*", destination: api + "/:path*" }];
        },
        async headers() {
          return [
            {
              source: "/:path*",
              headers: [
                {
                  key: "Permissions-Policy",
                  value: "microphone=(self), camera=(), geolocation=()",
                },
                { key: "X-Content-Type-Options", value: "nosniff" },
                { key: "Referrer-Policy", value: "no-referrer" },
                { key: "X-Frame-Options", value: "DENY" },
              ],
            },
          ];
        },
      }),
};
