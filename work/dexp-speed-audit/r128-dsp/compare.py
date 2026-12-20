"""Replay A, F, and the one-word G experiment. Write only results.json."""
import gc
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
WORK = HERE.parents[1]
sys.path.insert(0, str(WORK / "dexp-library-r12-6"))
import test_adaptive as linked
import check
import policy

G = "G_key450_forced550"
A, F = policy.RELEASE, policy.BURST
PINS = {
    "SYSTEM": "5f7c35d50706906b6cd73095d35f47bf9a71912be9dfe91410bcc1004d182ae0",
    "SYSTEM00": "b94a166b2764659dec6f1db8f357ccb9a7148cc44c52fa883f727f071608cecc",
}


def create(variant, mode, kind="Reader"):
    before, final, _ = linked.MODULES[variant]
    if mode == A:
        return getattr(policy, kind)(before, variant, policy.RELEASE)
    vm = getattr(linked, kind)(final, variant, policy.BURST)
    if mode == G:
        # Retain exactly the linked F early-key and idle handlers. Restore only
        # the previous DSP argument in the in-memory PMU dispatcher. No new
        # assembler, shortened delay, sleep bypass or override of a PMU owner.
        pc = 0x6005F63C + vm.d
        assert linked.target(final, pc) == linked.SELECT
        assert linked.u32(before, pc) == 0xE59F00B0
        assert policy.literal(before, pc) == 550
        assert linked.target(final, pc+4) == linked.target(before, pc+4) == vm.dsp
        vm.wr(pc, linked.u32(before, pc))
        # These flags drive the inherited assertions for DSP before/after STOP.
        # Keep the actual key, idle and guard observation hooks enabled.
        vm.policy, vm.restored = policy.RELEASE, False
        assert vm.early and vm.dynamic
    return vm


def frame(v, mode, kind, key, hot, irq=True):
    vm = create(v, mode, kind)
    r = vm.frame(key, hot, irq)
    summary = check.profile(r)
    assert summary["arm"] == 450 and summary["dsp"] == 550
    assert summary["wfi"] == (24 if mode == F else 550)
    assert bool(r["prior_stop"]) != hot
    return dict(summary=summary, key=r["key"]["routed"], key_boosts=r["key"]["boosts"],
                key_spins=r["key"]["spins"], key_waits=r["key"]["waits"],
                command=r["signal"]["command"], polls=r["polls"], ticks=r["ticks"],
                panel_delays=r["panel_delays"], display_waits=r["frame"]["waits"],
                after_display=r["frame"]["state"], wfi=r["after"]["wfi"][0],
                resume=r["after"]["end"], idle_requests=r["after"]["ops"])


def idle(v, mode, setting, display, busy=None):
    vm = create(v, mode)
    vm.ready()
    if setting == "early":
        vm.wr(vm.blmode, 1, 2)
    down = vm.press()["down"]
    assert down["boosts"] == int(mode != A and setting != "early")
    if display:
        vm.call(vm.start_pmu, 41)
        vm.call(vm.stop_pmu, 41)
    if setting in ("late", "persistent"):
        vm.wr(vm.blmode, 1, 2)
    if busy is not None:
        vm.call(vm.start_pmu, busy)
    vm.clear()
    states = []
    # Release was at tick 1500. Supply the actual timer dispatch up to 3000
    # ticks after release. Clear "late" only after the first idle callback.
    for now in (2499, 2500, 3499, 3500, 4500):
        vm.service(now)
        state = check.describe(vm)
        assert state["locks"] == 0
        state.update(since_up=now-1500, blmode=vm.rd(vm.blmode, 2))
        if mode == A:
            state["tag"] = None  # address is part of an unrelated callback on A
        states.append(state)
        if now == 2500:
            if setting == "late":
                vm.wr(vm.blmode, 0, 2)
            if busy is not None:
                vm.call(vm.stop_pmu, busy)
    assert not states[0]["stops"]
    assert all(s["arm"] == 24 for s in vm.sleeps)
    return dict(states=states, wfi=vm.sleeps, requests=vm.ops)


def run(v, mode):
    frames, pauses, sleep = {}, {}, {}
    for name, kind, key in [("menu", "Menu", policy.DOWN), ("next", "Book", policy.NX),
                            ("previous", "Book", policy.PREV)]:
        for hot in (False, True):
            label = name + ("_repeat" if hot else "_after_stop")
            frames[label] = frame(v, mode, kind, key, hot)
    frames["menu_no_irq"] = frame(v, mode, "Menu", policy.DOWN, False, False)
    for setting in ("normal", "early", "late", "persistent"):
        for display in (False, True):
            label = setting + ("_frame" if display else "_key")
            pauses[label] = idle(v, mode, setting, display)
    for owner in (41, 43):
        pauses[f"busy_{owner}"] = idle(v, mode, "persistent", True, owner)
    for auto in (False, True):
        for name, kwargs in (("normal", {}), ("low", dict(adc=560)), ("shutdown", dict(off=3600))):
            label = ("auto_" if auto else "button_") + name
            vm = create(v, mode)
            sleep[label] = vm.sleep_test(auto, **kwargs)
    return dict(frames=frames, pauses=pauses, wallpaper=sleep)


def verify(v, data):
    a, f, g = (data[key] for key in (A, F, G))
    gold = linked.AdaptiveFirmware.reference[v]
    for name, rec in g["frames"].items():
        for mode, other in [(A, a), (F, f)]:
            ref = other["frames"][name]
            for field in ("command", "polls", "ticks", "panel_delays"):
                assert rec[field] == ref[field], (v, name, field)
            if name != "menu_no_irq":
                assert linked.normalize(ref["summary"]) == gold[mode]["summary"][name]
        assert rec["wfi"] == a["frames"][name]["wfi"]
        assert rec["key"] == f["frames"][name]["key"]
        assert not rec["summary"]["epd_spins"]
    for key, record in g["wallpaper"].items():
        assert record["alarm"] == a["wallpaper"][key]["alarm"] == f["wallpaper"][key]["alarm"]
        assert record["wfi"] == a["wallpaper"][key]["wfi"]
        assert record["wfi"]["dsp"] == 550 and f["wallpaper"][key]["wfi"]["dsp"] == 24
    for key in ("normal_key", "normal_frame"):
        assert g["pauses"][key]["states"][-1]["stops"] == 3
    for key in ("late_key", "late_frame", "persistent_key", "persistent_frame"):
        state = g["pauses"][key]["states"][-1]
        assert (state["arm"], state["dsp"], state["idle"], state["stops"]) == (450, 550, 0, 0)
        assert f["pauses"][key]["states"][-1]["stops"] == 3


def main():
    if not __debug__:
        raise RuntimeError("Run without -O")
    linked.AdaptiveFirmware.setUpClass()
    results = {}
    try:
        for v, (before, final, _) in linked.MODULES.items():
            assert linked.fw.digest(final) == PINS[v]
            data = {}
            for mode in (G, A, F):
                print(v, mode, flush=True)
                data[mode] = run(v, mode)
                gc.collect()
            verify(v, data)
            for folder, raw in [(linked.HERE, final), (linked.BASE, before)]:
                assert (folder / (v+".rkw")).read_bytes() == raw
            results[v] = dict(input_a=linked.fw.digest(before), input_f=PINS[v], modes=data)
    finally:
        linked.AdaptiveFirmware.doClassCleanups()
    report = dict(passed=True, hardware_tested=False, variants=results,
                  scope="Unicorn ARM slots weighted by cached ARM clock up to EPD signal. "
                        "No physical PLL, panel, power or WFI time. No image output.")
    (HERE/"results.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
    print("OK")


if __name__ == "__main__":
    main()
