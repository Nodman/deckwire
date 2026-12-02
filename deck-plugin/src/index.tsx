import {
    ButtonItem,
    ConfirmModal,
    DropdownItem,
    Field,
    PanelSection,
    PanelSectionRow,
    ToggleField,
    showModal,
    staticClasses,
} from "@decky/ui";
import {
    addEventListener,
    callable,
    definePlugin,
    removeEventListener,
    toaster,
} from "@decky/api";
import { useEffect, useState } from "react";
import { FaPlug } from "react-icons/fa";

// Everything shown is read by the backend from the unit and /run/deckwire
// (py_modules/sdcd/service.py), never from what the panel last asked for.

type Mode = "network" | "shared" | "custom";
type Args = { mode: Mode; keep_back: boolean; mask: string; large: boolean; args: string };
type Unit = {
    installed: boolean;
    active: string;
    sub: string;
    on: boolean;
    enabled: boolean;
    pid: number | null;
    result: string;
};
type Link = {
    udc_state: string | null;
    speed: string | null;
    ncm_ifname: string | null;
    net: {
        ifname: string | null;
        up: boolean;
        deck_ip: string;
        mac_ip: string;
        leased: boolean;
        mtu?: number | null;
        mtu_asked?: number | null;
        firewall?: {
            firewalld: string | null;
            zone: string | null;
            opened: boolean;
            error: string | null;
        };
    } | null;
    warnings: string[];
};
// USB mode = the BIOS option "USB Dual Role Device". active: on right now.
// configured: what the next boot uses, or null if it can't be switched from here.
type UsbStatus = { bios: string; active: boolean; configured: boolean | null };
type State = {
    state: "off" | "starting" | "retrying" | "on" | "failed";
    unit: Unit;
    error: string | null;
    config: Args & { boot: boolean; exists: boolean };
    running: Args | null;
    link: Link | null;
    code: { plugin: string | null; copy: string | null; update_waiting: boolean };
    outside: { kind: "owner" | "old_unit"; pid: number | null; who: string }[];
    conflicts: string[];
    leftovers: string[];
    usb_mode: boolean;
    usb: UsbStatus;
    traffic: { cable_mbps: number | null; wifi_mbps: number | null } | null;
    deck_as_controller_installed: boolean;
    action_error: string | null;
    mac: MacView | null;
};
// The Mac's status from the host (mac-host patch 20), read by the backend over the cable.
// Every number may be null: the Mac couldn't read it.
type MacView = {
    ok: boolean;
    battery?: {
        pct: number | null;
        charging: boolean | null;
        on_ac: boolean | null;
        minutes_left: number | null;
    };
    cpu_pct?: number | null;
    gpu_pct?: number | null;
    thermal?: "nominal" | "fair" | "serious" | "critical" | null;
    chip_c?: number | null;
    lid_awake?: {
        setting: boolean | null;
        state: "off" | "on" | "refused" | "stopping" | "no-helper" | null;
        reason: string | null;
    };
};
type Run = (fn: () => Promise<State>) => () => void;

const getState = callable<[], State>("get_state");
const setPower = callable<[on: boolean], State>("set_power");
const setBoot = callable<[on: boolean], State>("set_boot");
const setMode = callable<[mode: string, keepBack: boolean], State>("set_mode");
const setLarge = callable<[on: boolean], State>("set_large");
const restart = callable<[], State>("restart");
type Check = { ok: boolean; rtt_ms: number | null; lines: string[] };
const checkLink = callable<[], Check>("check_link");
const stopOutside = callable<[], State>("stop_outside");
const setUsbMode = callable<[enabled: boolean], State>("set_usb_mode");
const getVersion = callable<[], string>("get_version");

const POLL_MS = 1000;
const MAC_IP = "10.77.90.2";
const MODES = [
    { data: "network", label: "Network only (controller over the stream)" },
    { data: "shared", label: "USB controller shared with Steam" },
];
const SPEED_NAMES: Record<string, string> = {
    "low-speed": "USB 1 (1.5 Mbit/s)",
    "full-speed": "USB 1 (12 Mbit/s)",
    "high-speed": "USB 2 (480 Mbit/s)",
    "super-speed": "USB 3 (5 Gbit/s)",
    "super-speed-plus": "USB 3 (10 Gbit/s)",
};
const RESTART_NOTE =
    "The cable restarts: a running stream stops for a moment, and the Mac may ask " +
    "“Allow accessory to connect?” again.";

function modeName(a: Args | null): string {
    if (!a) return "unknown";
    if (a.mode === "custom") return `Custom: ${a.args}`;
    const name = MODES.find((m) => m.data === a.mode)?.label ?? a.mode;
    return a.keep_back ? `${name}, back buttons kept for Steam` : name;
}

/** The headline under the main switch. */
function headline(s: State): string {
    switch (s.state) {
        case "off":
            return s.leftovers.length ? "Off, but something is left (see below)" : "Off";
        case "failed":
            return "Off: the last run failed";
        case "starting":
            return "Starting…";
        case "retrying":
            return "Can't start; retrying every 10 s";
        case "on": {
            const st = s.link?.udc_state;
            if (st === "configured")
                return `Connected, ${SPEED_NAMES[s.link?.speed ?? ""] ?? "unknown speed"}`;
            if (!st || st === "not attached") return "On: plug in the cable";
            return "On: waiting for the Mac";
        }
    }
}

function cableText(l: Link): string {
    const st = l.udc_state;
    if (st === "configured") return "Plugged in, set up by the Mac";
    if (!st || st === "not attached") return "Not plugged in";
    return `Plugged in, waiting for the Mac (${st})`;
}

function firewallText(l: Link): string {
    const fw = l.net?.firewall;
    if (!fw || !fw.firewalld) return "Unknown";
    if (fw.error) return `Not opened: ${fw.error}`;
    if (fw.firewalld !== "running") return `No firewall running (${fw.firewalld})`;
    if (fw.opened) return "Opened for the cable (trusted zone)";
    if (fw.zone === "trusted") return "The cable was already trusted";
    return `Not opened (zone ${fw.zone ?? "none"})`;
}

/** "Large packets" asked, but the Deck's kernel kept the link at another MTU. */
function mtuWarning(l: Link | null): string | null {
    const n = l?.net;
    if (!n?.mtu_asked || n.mtu == null || n.mtu === n.mtu_asked) return null;
    return `Large packets are on, but the cable runs at MTU ${n.mtu} (asked ${n.mtu_asked}). The Deck's kernel didn't take it.`;
}

/** The cable is up but the traffic comes over Wi-Fi (STATUS item 15). */
function pathHint(s: State): string | null {
    const t = s.traffic;
    if (!t || s.link?.udc_state !== "configured") return null;
    if ((t.wifi_mbps ?? 0) > 20 && (t.cable_mbps ?? 0) < 2)
        return (
            `Wi-Fi receives ${t.wifi_mbps} Mbit/s and the cable almost nothing. If a stream runs, ` +
            `it uses Wi-Fi: connect Punktfunk to ${MAC_IP}.`
        );
    return null;
}

const THERMAL_WORDS: Record<string, string> = {
    nominal: "Normal",
    fair: "Warm",
    serious: "Hot, may slow down",
    critical: "Very hot, slowing down",
};

function na(v: number | null | undefined, unit: string): string {
    return v == null ? "n/a" : `${Math.round(v)}${unit}`;
}

function batteryText(b: MacView["battery"]): string {
    if (!b || b.pct == null) return "n/a";
    const pct = `${Math.round(b.pct)}%`;
    if (b.charging) return `${pct}, charging`;
    if (b.on_ac) return `${pct}, on power`;
    if (b.on_ac === false) {
        const m = b.minutes_left;
        if (m == null || m <= 0) return `${pct}, on battery`;
        const h = Math.floor(m / 60);
        return `${pct}, on battery, about ${h ? `${h} h ` : ""}${Math.round(m % 60)} min left`;
    }
    return pct;
}

function lidText(l: NonNullable<MacView["lid_awake"]>): string {
    const why = l.reason ? `: ${l.reason}` : "";
    switch (l.state) {
        case "on":
            return "On: the Mac stays awake with the lid closed";
        case "off":
            return "Ready: starts with a stream";
        case "refused":
            return `Didn't start${why}`;
        case "stopping":
            return `Stopping, the Mac will sleep with the lid closed${why}`;
        case "no-helper":
            return "Not possible: the Mac's helper isn't installed";
        default:
            return "unknown";
    }
}

function Row({ label, text }: { label?: string; text: string }) {
    return (
        <PanelSectionRow>
            <Field label={label} description={text} />
        </PanelSectionRow>
    );
}

function confirm(title: string, text: string, ok: string, onOK: () => void) {
    showModal(
        <ConfirmModal
            strTitle={title}
            strDescription={text}
            strOKButtonText={ok}
            onOK={onOK}
        />,
    );
}

function useBackendState(): [State | null, (s: State) => void] {
    const [state, setState] = useState<State | null>(null);
    useEffect(() => {
        let alive = true;
        const read = () =>
            getState().then((s) => {
                if (alive) setState(s);
            });
        read();
        const timer = setInterval(read, POLL_MS); // only while the panel is open
        return () => {
            alive = false;
            clearInterval(timer);
        };
    }, []);
    return [state, setState];
}

function Problems({ s, run }: { s: State; run: Run }) {
    const hint = pathHint(s);
    const mtu = mtuWarning(s.link);
    return (
        <>
            {s.action_error && <Row label="⚠ Last action" text={s.action_error} />}
            {(s.state === "retrying" || s.state === "failed") && s.error && (
                <Row label="⚠ Why" text={s.error} />
            )}
            {(s.link?.warnings ?? []).map((w) => (
                <Row key={w} label="⚠ Check" text={w} />
            ))}
            {hint && <Row label="⚠ Stream path" text={hint} />}
            {mtu && <Row label="⚠ Large packets" text={mtu} />}
            {s.conflicts.map((c) => (
                <Row key={c} label="⚠ USB port" text={c} />
            ))}
            {s.outside.length > 0 && (
                <>
                    <Row
                        label="⚠ Started outside the plugin"
                        text={s.outside
                            .map((o) => `${o.who}${o.pid ? ` (pid ${o.pid})` : ""}`)
                            .join(", ")}
                    />
                    <PanelSectionRow>
                        <ButtonItem
                            layout="below"
                            onClick={() =>
                                confirm(
                                    "Stop the other cable?",
                                    "It was started outside this plugin (a console or the old manual service). " +
                                        "Stopping it drops the link to the Mac.",
                                    "Stop it",
                                    run(stopOutside),
                                )
                            }
                        >
                            Stop it
                        </ButtonItem>
                    </PanelSectionRow>
                </>
            )}
            {s.leftovers.length > 0 && (
                <>
                    {s.leftovers.map((l) => (
                        <Row key={l} label="⚠ Left over" text={l} />
                    ))}
                    <PanelSectionRow>
                        <ButtonItem layout="below" onClick={run(() => setPower(false))}>
                            Clean up
                        </ButtonItem>
                    </PanelSectionRow>
                </>
            )}
        </>
    );
}

/** "Check the cable": pings the Mac on demand (a dropped Mac MTU setting shows here). */
function CheckRows() {
    const [result, setResult] = useState<Check | null>(null);
    const [checking, setChecking] = useState(false);
    const check = async () => {
        setChecking(true);
        try {
            setResult(await checkLink());
        } finally {
            setChecking(false);
        }
    };
    return (
        <>
            <PanelSectionRow>
                <ButtonItem layout="below" disabled={checking} onClick={check}>
                    {checking ? "Checking…" : "Check the cable"}
                </ButtonItem>
            </PanelSectionRow>
            {result && (
                <Row label={result.ok ? "Check" : "⚠ Check"} text={result.lines.join(" ")} />
            )}
        </>
    );
}

function StatusRows({ s }: { s: State }) {
    const l = s.link;
    if (!s.unit.on || !l) return null;
    const t = s.traffic;
    return (
        <PanelSection title="Status">
            <Row label="Cable" text={cableText(l)} />
            {l.udc_state === "configured" && (
                <Row label="USB speed" text={SPEED_NAMES[l.speed ?? ""] ?? l.speed ?? "unknown"} />
            )}
            {l.net && (
                <>
                    <Row
                        label="Mac address"
                        text={l.net.leased ? `${l.net.mac_ip} given to the Mac` : "Not given out yet"}
                    />
                    <Row label="Firewall" text={firewallText(l)} />
                    {l.net.mtu_asked != null && (
                        <Row label="Large packets" text={`MTU ${l.net.mtu ?? "unknown"}`} />
                    )}
                </>
            )}
            <Row label="Controller" text={modeName(s.running)} />
            {t && (t.cable_mbps !== null || t.wifi_mbps !== null) && (
                <Row
                    label="Received"
                    text={`Cable ${t.cable_mbps ?? "–"} Mbit/s, Wi-Fi ${t.wifi_mbps ?? "–"} Mbit/s`}
                />
            )}
            <CheckRows />
        </PanelSection>
    );
}

function MacRows({ s }: { s: State }) {
    const m = s.mac;
    if (!m) return null;
    if (!m.ok)
        return (
            <PanelSection title="Mac">
                <Row text="Mac status: not available (the host is not running or too old)" />
            </PanelSection>
        );
    return (
        <PanelSection title="Mac">
            <Row label="Battery" text={batteryText(m.battery)} />
            <Row label="Load" text={`CPU ${na(m.cpu_pct, "%")}, GPU ${na(m.gpu_pct, "%")}`} />
            <Row
                label="Heat"
                text={`${m.thermal ? THERMAL_WORDS[m.thermal] : "n/a"}, chip ${na(m.chip_c, " °C")}`}
            />
            {m.lid_awake?.setting && <Row label="Lid-closed play" text={lidText(m.lid_awake)} />}
        </PanelSection>
    );
}

function SettingsRows({ s, busy, run }: { s: State; busy: boolean; run: Run }) {
    const c = s.config;
    const change = (mode: string, keepBack: boolean) => {
        const go = run(() => setMode(mode, keepBack));
        if (s.unit.on) confirm("Change the controller mode?", RESTART_NOTE, "Change and restart", go);
        else go();
    };
    const changeLarge = (on: boolean) => {
        const go = run(() => setLarge(on));
        if (s.unit.on) confirm("Change the packet size?", RESTART_NOTE, "Change and restart", go);
        else go();
    };
    const boot = s.unit.enabled
        ? "Now: the cable starts at boot."
        : s.unit.on
          ? "Now: the cable stays off after a restart."
          : "Now: nothing starts at boot, because the switch is off.";
    return (
        <PanelSection title="Settings">
            <PanelSectionRow>
                <DropdownItem
                    label="Controller"
                    layout="below"
                    disabled={busy}
                    rgOptions={
                        c.mode === "custom"
                            ? [...MODES, { data: "custom", label: `Custom: ${c.args}` }]
                            : MODES
                    }
                    selectedOption={c.mode}
                    onChange={(o) => {
                        if (o.data !== "custom") change(o.data as string, false);
                    }}
                />
            </PanelSectionRow>
            {c.mode === "shared" && (
                <PanelSectionRow>
                    <ToggleField
                        label="Keep the back buttons for Steam"
                        description="L4, R4, L5 and R5 stay with Steam (for Steam Input shortcuts) and don't reach the Mac."
                        checked={c.keep_back}
                        disabled={busy}
                        onChange={(v) => change("shared", v)}
                    />
                </PanelSectionRow>
            )}
            <PanelSectionRow>
                <ToggleField
                    label="Large packets"
                    description="Fewer, bigger packets on the cable. The Mac needs a one-time setup (see README)."
                    checked={c.large}
                    disabled={busy}
                    onChange={changeLarge}
                />
            </PanelSectionRow>
            {s.unit.on && s.running && s.running.args !== c.args && (
                <Row text={`Running with “${s.running.args}”; the next start uses “${c.args}”.`} />
            )}
            <PanelSectionRow>
                <ToggleField
                    label="Start with the Deck"
                    description={`Starts with the Deck only while the switch above is on. ${boot}`}
                    checked={c.boot}
                    disabled={busy}
                    onChange={(v) => run(() => setBoot(v))()}
                />
            </PanelSectionRow>
        </PanelSection>
    );
}

function UsbModeRows({ s }: { s: State }) {
    const u = s.usb;
    const switchable = u.configured !== null;
    const switchTo = (enable: boolean) =>
        confirm(
            enable ? "Turn on USB mode?" : "Turn off USB mode?",
            enable
                ? "The Deck restarts to turn it on. While USB mode is on, USB drives, hubs and docks " +
                      "may not work, the Deck can't boot from USB, and it charges slowly from a computer. " +
                      "You can turn it off here at any time."
                : "The Deck restarts and its USB-C port works normally again.",
            enable ? "Turn on and restart" : "Turn off and restart",
            async () => {
                const next = await setUsbMode(enable);
                if (next.usb.configured === enable) SteamClient.System.RestartPC();
            },
        );
    if (switchable && u.configured !== u.active) {
        return (
            <>
                <Row text={`USB mode turns ${u.configured ? "on" : "off"} after a restart.`} />
                <PanelSectionRow>
                    <ButtonItem layout="below" onClick={() => SteamClient.System.RestartPC()}>
                        Restart now
                    </ButtonItem>
                </PanelSectionRow>
            </>
        );
    }
    if (u.active) {
        return (
            <>
                <Row label="USB mode" text="On" />
                {switchable && !s.unit.on && (
                    <PanelSectionRow>
                        <ButtonItem layout="below" onClick={() => switchTo(false)}>
                            Turn off USB mode
                        </ButtonItem>
                    </PanelSectionRow>
                )}
            </>
        );
    }
    if (switchable) {
        return (
            <>
                <Row
                    label="USB mode is off"
                    text="The cable needs USB mode: it lets the USB-C port act as a device. Turning it on restarts the Deck."
                />
                <PanelSectionRow>
                    <ButtonItem layout="below" onClick={() => switchTo(true)}>
                        Turn on USB mode
                    </ButtonItem>
                </PanelSectionRow>
            </>
        );
    }
    return (
        <Row
            label="Turn on USB mode in the BIOS"
            text={
                `It can't be switched from here on BIOS ${u.bios || "(unknown)"}. ` +
                "Turn the Deck off, hold Volume + and press Power, then Setup Utility → Advanced → " +
                "USB Configuration → USB Dual Role Device: DRD."
            }
        />
    );
}

function SetupRows({ s, run }: { s: State; run: Run }) {
    return (
        <PanelSection title="Setup">
            <UsbModeRows s={s} />
            {s.code.update_waiting && (
                <>
                    <Row
                        label="Update waiting"
                        text="A new plugin version is installed. The running cable uses the old one until it restarts."
                    />
                    <PanelSectionRow>
                        <ButtonItem
                            layout="below"
                            onClick={() =>
                                confirm("Restart the cable?", RESTART_NOTE, "Restart", run(restart))
                            }
                        >
                            Restart the cable
                        </ButtonItem>
                    </PanelSectionRow>
                </>
            )}
            {s.deck_as_controller_installed && (
                <Row
                    label="Deck as Controller is installed"
                    text="Use one at a time. deckwire doesn't start while Deck as Controller is in use, and never touches it."
                />
            )}
        </PanelSection>
    );
}

function AboutSection({ s }: { s: State }) {
    const [version, setVersion] = useState("");
    useEffect(() => {
        getVersion().then(setVersion);
    }, []);
    return (
        <PanelSection title="About">
            <Row
                label="Version"
                text={
                    `${version || "unknown"} (code ${s.code.plugin ?? "?"}` +
                    `${s.code.copy ? `, service ${s.code.copy}` : ""}). ` +
                    "A fork of Deck as Controller 0.6.8 by jmedina21 (MIT)."
                }
            />
        </PanelSection>
    );
}

function Content() {
    const [s, setState] = useBackendState();
    const [busy, setBusy] = useState(false);
    if (!s) return null;

    const run: Run = (fn) => async () => {
        setBusy(true);
        try {
            setState(await fn());
        } finally {
            setBusy(false);
        }
    };

    return (
        <>
            <PanelSection>
                <PanelSectionRow>
                    <ToggleField
                        label="Cable to the Mac"
                        description={headline(s)}
                        checked={s.unit.on}
                        disabled={busy}
                        onChange={(on) => run(() => setPower(on))()}
                    />
                </PanelSectionRow>
                <Problems s={s} run={run} />
            </PanelSection>
            <StatusRows s={s} />
            <MacRows s={s} />
            <SettingsRows s={s} busy={busy} run={run} />
            <SetupRows s={s} run={run} />
            <AboutSection s={s} />
        </>
    );
}

export default definePlugin(() => {
    const errorListener = addEventListener<[string]>("error", (message) => {
        toaster.toast({ title: "deckwire", body: message });
    });
    const warningListener = addEventListener<[string]>("warning", (message) => {
        toaster.toast({ title: "deckwire cable", body: message });
    });
    const macListener = addEventListener<[string]>("mac", (message) => {
        toaster.toast({ title: "Mac", body: message });
    });
    return {
        name: "deckwire",
        titleView: <div className={staticClasses.Title}>deckwire</div>,
        content: <Content />,
        icon: <FaPlug />,
        onDismount() {
            removeEventListener("error", errorListener);
            removeEventListener("warning", warningListener);
            removeEventListener("mac", macListener);
        },
    };
});
