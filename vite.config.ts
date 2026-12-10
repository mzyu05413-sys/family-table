import { defineConfig } from "vite";
import uni from "@dcloudio/vite-plugin-uni";
import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";
let commit = "未知";
let dirty = false;
try {
  commit = execFileSync("git", ["rev-parse", "--short", "HEAD"], {
    encoding: "utf8",
    stdio: ["ignore", "pipe", "ignore"],
  }).trim();
  dirty = !!execFileSync("git", ["status", "--porcelain"], {
    encoding: "utf8",
  }).trim();
} catch {}
if (process.env.BUILD_COMMIT && process.env.BUILD_COMMIT !== "未知") commit = process.env.BUILD_COMMIT;
const buildInfo = {
  version: "3.0.0",
  date: new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Shanghai" }).format(
    new Date(),
  ),
  commit,
  dirty,
};
writeFileSync("backend/build-info.json", JSON.stringify(buildInfo));
export default defineConfig({
  define: { __BUILD_INFO__: JSON.stringify(buildInfo) },
  plugins: [
    uni(),
    {
      name: "build-record",
      generateBundle() {
        this.emitFile({
          type: "asset",
          fileName: "build-info.json",
          source: JSON.stringify(buildInfo),
        });
      },
    },
  ],
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8000" } },
});
