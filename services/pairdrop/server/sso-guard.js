import crypto from "node:crypto";

const DEFAULT_DEV_SECRET = "pairdrop-bff-assertion-local-dev-secret-2026-11-28";

function getAssertionSecret() {
    const isProd = (process.env.TOOLBOX_ENV || "development").toLowerCase() === "production";
    const raw = process.env.PAIRDROP_ASSERTION_SECRET || "";
    if (!raw) {
        if (isProd) {
            throw new Error("PAIRDROP_ASSERTION_SECRET (>=32 chars) is required in production");
        }
        return Buffer.from(DEFAULT_DEV_SECRET, "utf8");
    }
    if (raw.length < 32) {
        throw new Error("PAIRDROP_ASSERTION_SECRET must be at least 32 characters");
    }
    return Buffer.from(raw, "utf8");
}

function b64UrlEncode(buf) {
    return buf.toString("base64url");
}

export function verifyToolBoxAssertion(headerValue) {
    if (!headerValue || typeof headerValue !== "string" || !headerValue.includes(".")) {
        return null;
    }
    const parts = headerValue.split(".");
    if (parts.length !== 2) return null;
    const [body, sig] = parts;

    const expectedSig = b64UrlEncode(
        crypto.createHmac("sha256", getAssertionSecret()).update(body, "ascii").digest()
    );
    const sigBuf = Buffer.from(sig, "utf8");
    const expBuf = Buffer.from(expectedSig, "utf8");
    if (sigBuf.length !== expBuf.length || !crypto.timingSafeEqual(sigBuf, expBuf)) {
        return null;
    }

    let payload;
    try {
        payload = JSON.parse(Buffer.from(body, "base64url").toString("utf8"));
    } catch {
        return null;
    }
    if (payload.aud !== "pairdrop-service" || !payload.sub) {
        return null;
    }
    const nowSec = Math.floor(Date.now() / 1000);
    if (typeof payload.exp !== "number" || payload.exp < nowSec) {
        return null;
    }
    return {
        id: String(payload.sub),
        name: String(payload.name || payload.sub),
        dept: String(payload.dept || ""),
        role: String(payload.role || "employee"),
    };
}
