// Pure helpers for the Mac card: levels, colours and short texts. No React, no Decky,
// so tests/ui/levels.test.ts can run them under plain Node.

export type Level = "ok" | "warm" | "hot" | "none";
export type BatteryLevel = "normal" | "charging" | "low" | "critical" | "unknown";
export type Battery = {
    pct: number | null;
    charging: boolean | null;
    on_ac: boolean | null;
    minutes_left: number | null;
};
export type Thermal = "nominal" | "fair" | "serious" | "critical" | null | undefined;

// Steam's own variables when the panel runs in Steam; the fallbacks for anywhere else.
export const COLOR = {
    ok: "var(--gpColor-Green, #5ba32b)",
    warm: "var(--gpColor-Yellow, #ffc82c)",
    hot: "var(--gpColor-Red, #d94126)",
    none: "var(--gpSystemLighterGrey, #8b929a)",
    link: "var(--gpColor-Blue, #1a9fff)",
    text: "var(--gpSystemLightestGrey, #dcdedf)",
    dim: "var(--gpSystemLighterGrey, #8b929a)",
    track: "rgba(255, 255, 255, 0.12)",
};

export const LOAD_WARM = 70; // percent
export const LOAD_HOT = 90;
export const BATTERY_LOW = 30; // the same thresholds as the "Mac battery" toasts
export const BATTERY_CRITICAL = 10;
export const HEAT_MIN_C = 30; // the heat bar's empty and full points
export const HEAT_MAX_C = 105;
export const SLOW_LINK_MBPS = 5000; // below this the cable is USB 2: the link bar turns warm

export function clamp01(x: number): number {
    return Number.isFinite(x) ? Math.min(1, Math.max(0, x)) : 0;
}

export function loadLevel(pct: number | null | undefined): Level {
    if (pct == null) return "none";
    return pct >= LOAD_HOT ? "hot" : pct >= LOAD_WARM ? "warm" : "ok";
}

export function heatLevel(t: Thermal): Level {
    if (t === "nominal") return "ok";
    if (t === "fair") return "warm";
    if (t === "serious" || t === "critical") return "hot";
    return "none";
}

export function heatFraction(chipC: number | null | undefined): number {
    return chipC == null ? 0 : clamp01((chipC - HEAT_MIN_C) / (HEAT_MAX_C - HEAT_MIN_C));
}

export function batteryLevel(b: Battery | undefined): BatteryLevel {
    if (!b || b.pct == null) return "unknown";
    if (b.charging) return "charging";
    if (b.on_ac) return "normal";
    if (b.pct <= BATTERY_CRITICAL) return "critical";
    if (b.pct <= BATTERY_LOW) return "low";
    return "normal";
}

export const BATTERY_FILL: Record<BatteryLevel, string> = {
    normal: COLOR.text,
    charging: COLOR.ok,
    low: COLOR.warm,
    critical: COLOR.hot,
    unknown: COLOR.none,
};

export function duration(minutes: number): string {
    const m = Math.round(minutes);
    const h = Math.floor(m / 60);
    return h ? `${h} h ${m % 60} min` : `${m} min`;
}

/** The line next to the battery percent. */
export function batteryNote(b: Battery | undefined): string {
    if (!b || b.pct == null) return "Battery n/a";
    if (b.charging) return "Charging";
    if (b.on_ac) return "On power";
    if (b.on_ac === false)
        return b.minutes_left && b.minutes_left > 0 ? `${duration(b.minutes_left)} left` : "On battery";
    return "";
}

export function rate(mbps: number | null | undefined): string {
    if (mbps == null) return "–";
    if (mbps >= 1000) return `${(mbps / 1000).toFixed(1)} Gbit/s`;
    return `${mbps < 10 ? mbps.toFixed(1) : Math.round(mbps)} Mbit/s`;
}

/** Both directions with one unit: "↓ 585 · ↑ 3.2 Mbit/s". */
export function rates(rx: number | null | undefined, tx: number | null | undefined): string {
    if (rx == null && tx == null) return "↓ – · ↑ –";
    const giga = Math.max(rx ?? 0, tx ?? 0) >= 1000;
    const one = (v: number | null | undefined) =>
        v == null ? "–" : giga ? (v / 1000).toFixed(1) : v < 10 ? v.toFixed(1) : `${Math.round(v)}`;
    return `↓ ${one(rx)} · ↑ ${one(tx)} ${giga ? "Gbit/s" : "Mbit/s"}`;
}

export function speedName(maxMbps: number | null | undefined): string {
    if (!maxMbps) return "";
    return maxMbps >= 1000 ? `${maxMbps / 1000} Gbit/s` : `${maxMbps} Mbit/s`;
}

/** The busier direction against the negotiated USB speed (USB is full duplex). */
export function linkFraction(
    rx: number | null | undefined,
    tx: number | null | undefined,
    maxMbps: number | null | undefined,
): number {
    if (!maxMbps) return 0;
    return clamp01(Math.max(rx ?? 0, tx ?? 0) / maxMbps);
}

export function linkLevel(maxMbps: number | null | undefined): Level {
    if (!maxMbps) return "none";
    return maxMbps < SLOW_LINK_MBPS ? "warm" : "ok";
}

export type Lid = {
    setting: boolean | null;
    state: "off" | "on" | "refused" | "stopping" | "no-helper" | null;
    reason: string | null;
};

/** The lid-closed play badge; null when there is nothing to say (off or unknown). */
export function lidBadge(l: Lid | undefined): { text: string; level: Level } | null {
    if (l?.setting === false) return null;
    switch (l?.state) {
        case "on":
            return { text: "Lid-closed play", level: "ok" };
        case "refused":
            return { text: "Lid play refused", level: "warm" };
        case "stopping":
            return { text: "Lid play stopping", level: "hot" };
        case "no-helper":
            return { text: "Lid play: no helper", level: "none" };
        default:
            return null;
    }
}
