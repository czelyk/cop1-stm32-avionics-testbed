# Does the current dispatch path fill a second slot?

The [controlled hold experiment](CAPACITY-SERVICE-SCREEN.md) showed that
a second slot can prevent retransmissions when the receiver deliberately
holds the first FDU for 15 SysTick increments. This follow-up measures the
actual path in the fixture and checks whether the same effect appears with
a different set of offered commands and zero inserted delay.

## Design

The existing STM32 timing build validates the packet headers and copies
accepted commands out of the receive slot. The comparison moves the
same 152 bytes of UART diagnostics before or after release. This uses
the two already tested modes from the [holding pilot](HOLDING-PILOT.md).
It neither adds a task nor makes the slot wait for an application command
to complete. Production command-ingest software can forward messages to
an application bus, for example in [NASA CFS Command Ingest](https://github.com/nasa/CFS_CI).
This bench does not implement the rest of that path.

First, measure each of six payload shapes with isolated frame delivery,
both diagnostic modes and both mode orders. The 14-, 64-, 128- and 256-byte
single packets cover the packet sizes available in the replay generator.
Four packed 64-byte packets and eighteen packed 14-byte packets exercise
dense FDUs. Every measurement also checks the exact committed bytes,
reply CRC and CLCW report. The emulator logs entry to the existing
ownership marker with argument 1 when the pool becomes occupied and
argument 0 when it empties. These are marker-entry times before the GPIO
writes and delimit one FDU in the paced one-slot calibration.
See the [Renode symbol hook documentation](https://renode.readthedocs.io/en/latest/basic/renode-testing-api.html#hooks-at-symbols).

Then run Yamcs and the same timing-build ELF with no marker hooks
installed. The replay uses 24 offered commands from seed 137, held
separate from the prior seed 67 pressure screen. The rate (256 kbit/s),
feedback timer setting (100 ms), 261-byte early reply trigger, and CPU
setting (100 MIPS) are the same as the pressure screen. Each test starts
fresh processes. Each diagnostic mode runs once with one slot and once
with two. The second execution reverses the slot order. Neither set
erases a frame. The comparison looks for a full-pool rejection in the
one-slot run, overlapping admissions in the two-slot run, or differences
in retransmissions or exact replies.

## Results

All 48 paced calibration trials completed. Instruction counts and
virtual durations were identical across repeats for each payload shape
and diagnostic mode.

| FDU payload | Inline diagnostic timing (instructions / virtual us) | Deferred (instructions / virtual us) |
| --- | ---: | ---: |
| One 14-byte packet | 5,563 / 55.63 | 4,187 / 41.87 |
| One 64-byte packet | 5,763 / 57.63 | 4,387 / 43.87 |
| One 128-byte packet | 6,019 / 60.19 | 4,643 / 46.43 |
| One 256-byte packet | 6,531 / 65.31 | 5,155 / 51.55 |
| Four 64-byte packets | 6,627 / 66.27 | 5,251 / 52.51 |
| Eighteen 14-byte packets | 7,059 / 70.59 | 5,683 / 56.83 |

Moving the diagnostic transmit after release shortened ownership by
1,376 emulated instructions (13.76 virtual microseconds) for every shape.
An initial calibration stopped at the first 256-byte packet because the
30 ms harness collection limit expired. The completed runs use a 100 ms
limit for these paced exchanges, without a change to guest processing.

Across all eight Yamcs runs, each case returned 24/24 exact responses
and sent 15 TC frames. No case recorded a full-pool rejection,
byte-identical repeat, or received CLCW WAIT or RETRANSMIT. Peak occupancy
was one even with two slots configured. The shortest logged host ingress
gap was 2,157 virtual microseconds across all eight cases. The maximum
command-to-reply time was 380.476 virtual ms in all eight. The p95 was
373.958 virtual ms except for the one-slot inline case when run first
(378.958 virtual ms).

## Limits and decision

The guest timestamp and instruction count agree at the configured
100 MIPS. They come from the same emulated CPU and timebase. They do
not provide independent physical timing. The replay logs injection of
complete host messages and collects output in steps of up to 5 ms.
The smallest logged injection gap describes the offered replay and may
differ from the arrival gap at the firmware parser. The protocol
outcomes and observed occupancy are the comparison endpoints.
Differences in reported latency at a single collection step cannot
establish a capacity effect.

This workload supplies no case for adding a slot to this fixture.
The pressure screen remains a demonstration of what can happen when
a slow consumer retains a slot. An IAC argument about real buffer
sizing would need a documented workload that retains FDUs across
admissions, an independent workload or physical measurement, and a
comparison with releasing the receive slot earlier. Repeating the
synthetic hold sweep alone would leave that evidence gap open.

## Reproduce

Prepare the Yamcs dependencies and use the existing Windows Arm
toolchain and Renode environment.

```powershell
python tools/prepare_yamcs.py
python tests/run_capacity_pair.py --measure-dispatch
python tests/run_capacity_pair.py --measure-dispatch --reverse
python tests/summarize_capacity_pair.py RUN_DIRECTORY/work/capacity-pair --measure-dispatch
```

Each run keeps its calibration JSON, raw Renode log and replay traces in
a new directory. [Packaged raw case files and markers](../evidence/dispatch-capacity/raw-runs.zip)
can be checked against the [first order](../evidence/dispatch-capacity/one-first.json)
and [reverse order](../evidence/dispatch-capacity/two-first.json)
summaries.
