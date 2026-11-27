import express from "express";
import RateLimit from "express-rate-limit";
import {fileURLToPath} from "url";
import path, {dirname} from "path";
import http from "http";
import {verifyToolBoxAssertion} from "./sso-guard.js";

export default class PairDropServer {

    constructor(conf) {
        const app = express();
        app.disable("x-powered-by");

        if (conf.rateLimit) {
            const limiter = RateLimit({
                windowMs: 5 * 60 * 1000,
                max: 1000,
                standardHeaders: true,
                legacyHeaders: false,
            });
            app.use(limiter);
            app.set("trust proxy", conf.rateLimit);
        }

        // Enforce Tool Box SSO BFF assertion on all HTTP endpoints (except local health probe)
        app.get("/healthz", (_req, res) => {
            res.json({ ok: true, wsFallback: Boolean(conf.wsFallback), disableIpRoom: Boolean(conf.disableIpRoom) });
        });

        app.use((req, res, next) => {
            const user = verifyToolBoxAssertion(req.headers["x-toolbox-assertion"]);
            if (!user) {
                res.status(401).json({ detail: "Unauthorized: valid Tool Box SSO assertion required." });
                return;
            }
            req.ssoUser = user;
            next();
        });

        const __filename = fileURLToPath(import.meta.url);
        const __dirname = dirname(__filename);
        const publicPathAbs = path.join(__dirname, "../public");

        app.use(express.static(publicPathAbs, { index: false }));

        app.get("/config", (req, res) => {
            res.json({
                signalingServer: conf.signalingServer,
                buttons: conf.buttons || {},
                wsFallback: Boolean(conf.wsFallback),
                maxFileBytes: conf.maxFileBytes,
                user: req.ssoUser,
            });
        });

        app.get("/", (_req, res) => {
            res.sendFile(path.join(publicPathAbs, "engine.html"));
        });

        app.get("/engine.html", (_req, res) => {
            res.sendFile(path.join(publicPathAbs, "engine.html"));
        });

        const hostname = conf.localhostOnly ? "127.0.0.1" : null;
        const server = http.createServer(app);
        server.listen(conf.port, hostname);

        server.on("error", (err) => {
            if (err.code === "EADDRINUSE") {
                console.error(err);
                process.exit(1);
            }
        });

        this.server = server;
    }
}
