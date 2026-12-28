"""Compare two builds on identical lossless QOI encodes on Linux."""
import argparse
import json
from pathlib import Path
import random
from statistics import median
import subprocess
import tempfile

from run import measure


def compare(source, tools, runs):
    outputs = {key: source.with_name(key + ".qoi") for key in tools}
    commands = {key: [tool, "-v", "error", "-y", "-i", source, "-pix_fmt", "rgb24", outputs[key]]
                for key, tool in tools.items()}
    samples = {key: [] for key in tools}
    for i in range(runs + 1):
        for key in (list(tools) if i % 2 else list(reversed(tools))):
            sample = measure(commands[key])
            if i:
                samples[key].append(sample)
    if outputs["before"].read_bytes() != outputs["after"].read_bytes():
        raise ValueError(f"compressed bytes differ for {source.name}")

    def pixels(path):
        return subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-pix_fmt", "rgb24",
                                        "-f", "rawvideo", "-"], timeout=60)
    if pixels(source) != pixels(outputs["after"]):
        raise ValueError(f"pixel mismatch for {source.name}")
    result = {"file_bytes": outputs["after"].stat().st_size}
    for key, rows in samples.items():
        result[key] = {"median_ms": median(x["ms"] for x in rows),
                       "median_peak_kib": median(x["peak_kib"] for x in rows), "samples": rows}
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("before", type=Path, help="previous Rattle ffmpeg binary")
    parser.add_argument("--after", type=Path, default=Path("build/ffmpeg"))
    parser.add_argument("--runs", type=int, default=6)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("expected at least one run")
    with tempfile.TemporaryDirectory() as tmp:
        pattern = Path(tmp, "pattern.ppm")
        noise = Path(tmp, "noise.ppm")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=1920x1080",
                        "-frames:v", "1", pattern], check=True)
        noise.write_bytes(b"P6\n1920 1080\n255\n" + random.Random(912).randbytes(1920 * 1080 * 3))
        tools = {"before": args.before.resolve(), "after": args.after.resolve()}
        print(json.dumps({p.stem: compare(p, tools, args.runs) for p in (pattern, noise)}, indent=2))


if __name__ == "__main__":
    main()
