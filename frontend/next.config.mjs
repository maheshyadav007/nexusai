import { networkInterfaces } from "node:os";
import appConfig from "./app.config.json" with { type: "json" };

// The same list the backend reads, for reaching the app at any other address.
const extraHosts = (process.env.NEXUSAI_ALLOWED_ORIGINS ?? "").split(",").filter(Boolean).map((origin) => new URL(origin.trim()).hostname);

// This computer's own addresses, so its live connection works when it's opened by IP.
const ownAddresses = Object.values(networkInterfaces()).flat().filter((net) => net?.family === "IPv4").map((net) => net.address);

export default {
  ...(process.env.NEXUSAI_DESKTOP_BUILD === "1" ? { output: "standalone" } : {}),
  // The test instance builds into its own folder, so building it never touches the app you use.
  ...(process.env.NEXUSAI_NEXT_DIR ? { distDir: process.env.NEXUSAI_NEXT_DIR } : {}),
  // Compression holds back streamed events until a buffer fills, and this server is local.
  compress: false,
  // Next trusts only localhost in development, and blocks its live connection elsewhere.
  allowedDevOrigins: [...appConfig.devOrigins, ...ownAddresses, ...extraHosts],
  // It would sit on top of the chat's Send button. Build errors still show their own overlay.
  devIndicators: false,
  // Requests pass through proxy.ts, which would cut off an upload past its 10 MB default.
  // The backend's max_upload_bytes is the real limit.
  // The browser tests keep no compile cache: it grew to gigabytes in every work folder.
  experimental: { proxyClientMaxBodySize: "210mb", turbopackFileSystemCacheForDev: process.env.NEXUSAI_NO_DEV_CACHE !== "1" },
  async rewrites() {
    // The desktop proxy selects its backend port at launch, after this build is made.
    if (process.env.NEXUSAI_DESKTOP_BUILD === "1") return [];
    return [{ source: "/api/:path*", destination: `${process.env.NEXUSAI_BACKEND_URL ?? appConfig.backendUrl}/api/:path*` }];
  },
};
