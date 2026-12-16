export default {
  poweredByHeader: false,
  agentRules: false,
  experimental: { agentUpgrade: false },
  logging: { incomingRequests: false },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination:
          (process.env.API_ORIGIN || "http://127.0.0.1:8000") + "/api/:path*",
      },
    ];
  },
};
