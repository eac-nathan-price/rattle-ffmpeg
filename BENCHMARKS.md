# Measuring the command-line tools

On Linux, build both programs and run the harness from the project root.
Use an idle machine. Keep the reference FFmpeg on PATH.

```sh
scripts/rattle.sh build
python3 benchmarks/run.py --runs 5 > results.json
```

The harness generates a three-second 1280×720 H.264 clip at 30 fps with
libx264, CRF 23. It measures three separate workloads.

| Workload | Timed operation |
| --- | --- |
| startup | Print the version and exit |
| probe | Read stream metadata and write JSON to a discarded output |
| decode | Decode 90 video frames into the null muxer, with one decoder thread |

Each implementation gets an untimed warm-up for each case. Order alternates
between rounds. JSON includes individual wall times, median milliseconds,
maximum peak resident memory in KiB, decode throughput, executable sizes,
CPU, kernel and reference version. Timing includes process creation. RSS is
reported by Linux wait4 and may include process creation overhead. The
reference can still use SIMD. Results describe warm files and a specific
machine, not encoding quality or general codec performance.

Use the manually dispatched workflow to collect a fresh report on a hosted
runner. Compare timings on the same machine. Before expanding the table to
encoding, define a fixed quality target, report output sizes and measure
quality with an independent decoder.
