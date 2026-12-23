import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  timeout: 65000,
  use: {
    channel: process.env.VT_CHANNEL || undefined,
    baseURL: process.env.VT_WEB || "http://localhost:3000",
    launchOptions: {
      args: [
        "--use-fake-device-for-media-stream",
        "--use-fake-ui-for-media-stream",
      ],
    },
  },
});
