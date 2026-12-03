import fs from "node:fs";
import path from "node:path";
import {fileURLToPath} from "node:url";
import PairDropServer from "./server.js";
import PairDropWsServer from "./ws-server.js";
import {getAssertionSecret} from "./sso-guard.js";

// Fail fast if PAIRDROP_ASSERTION_SECRET is missing or too short
getAssertionSecret();

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const defaultRtcPath = path.join(__dirname, "../rtc_config.intranet.json");

process.on("SIGINT", () => process.exit(0));
process.on("SIGTERM", () => process.exit(0));

const conf = {
    debugMode: process.env.DEBUG_MODE === "true",
    port: Number(process.env.PORT || 3009),
    // Corporate default: WS_FALLBACK MUST remain false unless explicitly approved
    wsFallback: process.argv.includes("--include-ws-fallback") || process.env.WS_FALLBACK === "true",
    // Corporate default: global IP room discovery MUST remain disabled
    disableIpRoom: process.env.DISABLE_IP_ROOM !== "false",
    localhostOnly: process.argv.includes("--localhost-only") || process.env.LOCALHOST_ONLY !== "false",
    rateLimit: process.argv.includes("--rate-limit") || process.env.RATE_LIMIT === "true" ? 1 : false,
    signalingServer: false,
    roomTtlMs: Number(process.env.PAIRDROP_ROOM_TTL_MS || 2 * 3600 * 1000),
    hostGraceMs: Number(process.env.PAIRDROP_HOST_GRACE_MS || 15000),
    maxFileBytes: Number(process.env.PAIRDROP_MAX_FILE_BYTES || 100 * 1024 * 1024),
    rtcConfig: process.env.RTC_CONFIG && process.env.RTC_CONFIG !== "false"
        ? JSON.parse(fs.readFileSync(process.env.RTC_CONFIG, "utf8"))
        : JSON.parse(fs.readFileSync(defaultRtcPath, "utf8")),
};

const httpServer = new PairDropServer(conf);
new PairDropWsServer(httpServer.server, conf);
console.log(
    `[PairDrop Service] Listening on ${conf.localhostOnly ? "127.0.0.1" : "0.0.0.0"}:${conf.port} ` +
    `(wsFallback=${conf.wsFallback}, disableIpRoom=${conf.disableIpRoom})`
);
