"""Measure the executed receive-dispatch path without inserting a delay."""
from decimal import Decimal
import json
from pathlib import Path
import re
import struct

from run_holding import exchange, reset
from run_timing import frame, require, verify_tm


# Fit in a single 256-byte FDU. Cover both maximum bytes and packet count.
SHAPES = ((14,), (64,), (128,), (256,), (64,) * 4, (14,) * 18)
MARKER = re.compile(r"FDU_PROBE ([01]) (\d+) (\d+(?:\.\d+)?)")
HOOK_SCRIPT = (
    "cpu.WarningLog('FDU_PROBE {0} {1} {2}', cpu.GetRegister(0).RawValue, "
    "cpu.ExecutedInstructions, monitor.Machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds)"
)


def measure_dispatch(renode_class, run, reverse):
    target = renode_class("dispatch_calibration")
    trials = []
    try:
        target.cmd(f'cpu AddHook `sysbus GetSymbolAddress "probe_owned"` "{HOOK_SCRIPT}"')
        orders = ((2, 1), (1, 2)) if reverse else ((1, 2), (2, 1))
        for order in orders:
            for mode in order:
                reset(target, 255, mode)
                for index, shape in enumerate(SHAPES):
                    sequence = (255 + index) % 256
                    commands = [
                        struct.pack(">HHHQ", 0x1042, 0xc000 | slot, size - 7, index * 32 + slot)
                        + bytes([slot]) * (size - 14)
                        for slot, size in enumerate(shape)
                    ]
                    data = b"".join(commands)
                    accepted, _, committed = exchange(
                        target, 1, [0x83, 0x80, 0x81], frame(sequence, data), renode_steps=100
                    )
                    fields = struct.unpack("<10I", accepted)
                    require(fields[0] == len(data) and fields[3] == 1 and committed == data,
                            "Calibration admission or commit mismatch")
                    [tm, _] = exchange(target, 4, [0x82, 0x80])
                    verify_tm(tm, commands, (sequence + 1) % 256)
                    trials.append(dict(mode=mode, packet_lengths=shape, fdu_bytes=len(data),
                                       command_count=len(commands), sequence=sequence))
    finally:
        target.close()

    log = Path(target.log.name).read_text(encoding="utf-8")
    markers = MARKER.findall(log)
    require(len(markers) == 2 * len(trials), "Missing or extra ownership markers")
    for trial, start, stop in zip(trials, markers[::2], markers[1::2], strict=True):
        require((start[0], stop[0]) == ("1", "0"), "Unexpected ownership marker sequence")
        instructions = int(stop[1]) - int(start[1])
        virtual_us = Decimal(stop[2]) - Decimal(start[2])
        # The selected CPU runs at a configured 100 MIPS. Compare the two
        # counters with a tolerance for timestamp rounding at the hooks.
        require(instructions > 0 and abs(virtual_us - Decimal(instructions) / 100) <= Decimal("0.02"),
                "Guest-time and executed-instruction deltas disagree")
        trial.update(start_instructions=int(start[1]), release_instructions=int(stop[1]),
                     start_virtual_us=start[2], release_virtual_us=stop[2],
                     owned_instructions=instructions, owned_virtual_us=float(virtual_us))
    evidence = dict(physical_measurements=False, clock_mips=100, calibration=trials)
    (run / "dispatch-calibration.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
