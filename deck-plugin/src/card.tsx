// The Mac card at the top of the panel: battery, CPU, GPU, heat and the cable link.
// Plain elements and inline SVG only, so it renders outside Steam too (tests/ui/harness).
import type { CSSProperties } from "react";
import {
    BATTERY_FILL,
    COLOR,
    Battery,
    Level,
    Lid,
    Thermal,
    batteryLevel,
    batteryNote,
    heatFraction,
    heatLevel,
    lidBadge,
    linkFraction,
    linkLevel,
    loadLevel,
    rates,
    speedName,
} from "./levels";

export type MacReading = {
    ok: boolean;
    battery?: Battery;
    cpu_pct?: number | null;
    gpu_pct?: number | null;
    thermal?: Thermal;
    chip_c?: number | null;
    lid_awake?: Lid;
};
export type LinkReading = {
    rx_mbps: number | null;
    tx_mbps: number | null;
    max_mbps: number | null;
};

const small: CSSProperties = {
    fontSize: "11px",
    lineHeight: "14px",
    letterSpacing: "0.04em",
    textTransform: "uppercase",
    color: COLOR.dim,
};

/** A battery drawn like the Deck's: outline, nub, fill by charge, a bolt while charging. */
export function BatteryIcon({ b }: { b: Battery | undefined }) {
    const level = batteryLevel(b);
    const width = Math.round(24 * Math.min(1, Math.max(0, (b?.pct ?? 0) / 100)));
    return (
        <svg width="36" height="18" viewBox="0 0 36 18" aria-hidden="true" style={{ flex: "none" }}>
            <rect x="1" y="1" width="30" height="16" rx="3" fill="none" stroke={COLOR.text} strokeWidth="2" />
            <rect x="32" y="6" width="3" height="6" rx="1" fill={COLOR.text} />
            {width > 0 && <rect x="4" y="4" width={width} height="10" rx="1" fill={BATTERY_FILL[level]} />}
            {level === "charging" && (
                <path
                    d="M17.5 2.5 L11 10 H15.5 L14 15.5 L21 8 H16.5 Z"
                    fill={COLOR.text}
                    stroke="#0e141b"
                    strokeWidth="1"
                    strokeLinejoin="round"
                />
            )}
        </svg>
    );
}

export function Bar({ fraction, color }: { fraction: number; color: string }) {
    const pct = Math.min(100, Math.max(0, fraction * 100));
    return (
        <div style={{ height: "4px", borderRadius: "2px", background: COLOR.track, overflow: "hidden" }}>
            <div
                style={{
                    width: pct > 0 ? `max(2px, ${pct}%)` : "0",
                    height: "100%",
                    borderRadius: "2px",
                    background: color,
                }}
            />
        </div>
    );
}

function Meter({
    label,
    value,
    fraction,
    level,
}: {
    label: string;
    value: string;
    fraction: number;
    level: Level;
}) {
    return (
        <div style={{ minWidth: 0 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: "4px" }}>
                <span style={small}>{label}</span>
                <span style={{ fontSize: "14px", fontWeight: 600, color: level === "none" ? COLOR.dim : COLOR.text }}>
                    {value}
                </span>
            </div>
            <div style={{ marginTop: "3px" }}>
                <Bar fraction={fraction} color={COLOR[level]} />
            </div>
        </div>
    );
}

function pct(v: number | null | undefined): string {
    return v == null ? "n/a" : `${Math.round(v)}%`;
}

const card: CSSProperties = {
    padding: "8px 10px",
    borderRadius: "4px",
    background: "rgba(255, 255, 255, 0.05)",
    display: "flex",
    flexDirection: "column",
    gap: "8px",
};

/** One quiet line when the Mac's status can't be read. */
export function QuietLine({ text }: { text: string }) {
    return <div style={{ ...small, textTransform: "none", letterSpacing: 0, padding: "2px 0" }}>{text}</div>;
}

export function MacCard({ mac, link }: { mac: MacReading; link: LinkReading }) {
    const b = mac.battery;
    const badge = lidBadge(mac.lid_awake);
    const heat = heatLevel(mac.thermal);
    const reason = mac.lid_awake?.reason;
    return (
        <div style={card}>
            <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", columnGap: "8px", rowGap: "4px" }}>
                <BatteryIcon b={b} />
                <span style={{ fontSize: "20px", fontWeight: 700, color: COLOR.text, lineHeight: "22px", flex: "none" }}>
                    {b?.pct == null ? "–" : `${Math.round(b.pct)}%`}
                </span>
                <span style={{ fontSize: "12px", color: COLOR.dim, whiteSpace: "nowrap", flex: "none" }}>
                    {batteryNote(b)}
                </span>
                {badge && (
                    <span
                        style={{
                            marginLeft: "auto",
                            fontSize: "10px",
                            lineHeight: "16px",
                            padding: "0 6px",
                            borderRadius: "8px",
                            whiteSpace: "nowrap",
                            color: "#0e141b",
                            background: COLOR[badge.level],
                        }}
                        title={reason ?? undefined}
                    >
                        {badge.text}
                    </span>
                )}
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: "10px" }}>
                <Meter label="CPU" value={pct(mac.cpu_pct)} fraction={(mac.cpu_pct ?? 0) / 100} level={loadLevel(mac.cpu_pct)} />
                <Meter label="GPU" value={pct(mac.gpu_pct)} fraction={(mac.gpu_pct ?? 0) / 100} level={loadLevel(mac.gpu_pct)} />
                <Meter
                    label="Heat"
                    value={mac.chip_c == null ? "n/a" : `${Math.round(mac.chip_c)}°`}
                    fraction={heatFraction(mac.chip_c)}
                    level={heat}
                />
            </div>
            <div>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: "6px" }}>
                    <span style={small}>Link</span>
                    <span style={{ fontSize: "12px", color: COLOR.text, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", minWidth: 0 }}>
                        {rates(link.rx_mbps, link.tx_mbps)}
                    </span>
                    <span style={{ fontSize: "11px", color: COLOR.dim, whiteSpace: "nowrap" }}>
                        {speedName(link.max_mbps)}
                    </span>
                </div>
                <div style={{ marginTop: "3px" }}>
                    <Bar
                        fraction={linkFraction(link.rx_mbps, link.tx_mbps, link.max_mbps)}
                        color={linkLevel(link.max_mbps) === "warm" ? COLOR.warm : COLOR.link}
                    />
                </div>
            </div>
            {reason && (mac.lid_awake?.state === "refused" || mac.lid_awake?.state === "stopping") && (
                <div style={{ fontSize: "11px", color: COLOR.dim }}>Lid: {reason}</div>
            )}
        </div>
    );
}
