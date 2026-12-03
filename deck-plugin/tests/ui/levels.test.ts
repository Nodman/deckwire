// The Mac card's levels and texts (src/levels.ts), under plain Node: pnpm test:ui
import assert from "node:assert/strict";
import { test } from "node:test";
import {
    batteryLevel,
    batteryNote,
    heatFraction,
    heatLevel,
    lidBadge,
    linkFraction,
    linkLevel,
    loadLevel,
    rate,
    rates,
    speedName,
} from "../../src/levels.ts";

const bat = (pct: number | null, charging: boolean | null, on_ac: boolean | null, minutes_left: number | null = null) =>
    ({ pct, charging, on_ac, minutes_left });

test("battery level: charging and power win, then the toast thresholds", () => {
    assert.equal(batteryLevel(bat(5, true, true)), "charging");
    assert.equal(batteryLevel(bat(5, false, true)), "normal");
    assert.equal(batteryLevel(bat(50, false, false)), "normal");
    assert.equal(batteryLevel(bat(30, false, false)), "low");
    assert.equal(batteryLevel(bat(10, false, false)), "critical");
    assert.equal(batteryLevel(bat(null, false, false)), "unknown");
    assert.equal(batteryLevel(undefined), "unknown");
});

test("battery note", () => {
    assert.equal(batteryNote(bat(80, true, true)), "Charging");
    assert.equal(batteryNote(bat(100, false, true)), "On power");
    assert.equal(batteryNote(bat(60, false, false, 130)), "2 h 10 min left");
    assert.equal(batteryNote(bat(60, false, false, 45)), "45 min left");
    assert.equal(batteryNote(bat(60, false, false, null)), "On battery");
    assert.equal(batteryNote(bat(null, null, null)), "Battery n/a");
});

test("load and heat levels", () => {
    assert.deepEqual([0, 69, 70, 89, 90, 100].map(loadLevel), ["ok", "ok", "warm", "warm", "hot", "hot"]);
    assert.equal(loadLevel(null), "none");
    assert.deepEqual(["nominal", "fair", "serious", "critical", null].map((t) => heatLevel(t as never)),
        ["ok", "warm", "hot", "hot", "none"]);
    assert.equal(heatFraction(30), 0);
    assert.equal(heatFraction(105), 1);
    assert.equal(heatFraction(200), 1);
    assert.equal(heatFraction(null), 0);
});

test("link bar: the busier direction against the USB speed", () => {
    assert.equal(linkFraction(600, 12, 10000), 0.06);
    assert.equal(linkFraction(10, 400, 480), 400 / 480);
    assert.equal(linkFraction(20000, 0, 10000), 1);
    assert.equal(linkFraction(600, null, null), 0);
    assert.equal(linkLevel(480), "warm");
    assert.equal(linkLevel(10000), "ok");
    assert.equal(linkLevel(null), "none");
});

test("rates and speeds", () => {
    assert.equal(rate(null), "–");
    assert.equal(rate(0.44), "0.4 Mbit/s");
    assert.equal(rate(585.4), "585 Mbit/s");
    assert.equal(rate(1234), "1.2 Gbit/s");
    assert.equal(rates(585.4, 3.2), "↓ 585 · ↑ 3.2 Mbit/s");
    assert.equal(rates(1200, 5), "↓ 1.2 · ↑ 0.0 Gbit/s");
    assert.equal(rates(null, null), "↓ – · ↑ –");
    assert.equal(speedName(10000), "10 Gbit/s");
    assert.equal(speedName(480), "480 Mbit/s");
    assert.equal(speedName(null), "");
});

test("lid badge only when there is something to say", () => {
    const lid = (state: string | null) => ({ setting: true, state, reason: null }) as never;
    assert.equal(lidBadge(lid("off")), null);
    assert.equal(lidBadge(lid(null)), null);
    assert.equal(lidBadge(undefined), null);
    assert.deepEqual(lidBadge(lid("on")), { text: "Lid-closed play", level: "ok" });
    assert.equal(lidBadge(lid("stopping"))?.level, "hot");
    assert.equal(lidBadge({ setting: false, state: "no-helper", reason: null }), null);
});
