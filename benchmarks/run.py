"""Linux benchmark. Measure process startup, H.264 decoding and metadata reads."""
import argparse
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import tempfile
import time


def measure(command):
    start = time.perf_counter()
    with subprocess.Popen(command, stdout=subprocess.DEVNULL, stdin=subprocess.DEVNULL) as proc:
        _, status, usage = os.wait4(proc.pid, 0)
        proc.returncode = os.waitstatus_to_exitcode(status)
        if proc.returncode:
            raise subprocess.CalledProcessError(proc.returncode, command)
    return {"ms": (time.perf_counter() - start) * 1000, "peak_kib": usage.ru_maxrss}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ours", type=Path, default=Path("build"))
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--extended", action="store_true", help="also measure VP8, VP9, scale and remux")
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("expected at least one run")
    with tempfile.TemporaryDirectory() as tmp:
        clip = str(Path(tmp, "clip.mp4"))
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=3",
                        "-c:v", "libx264", "-threads", "1", "-crf", "23", clip], check=True)
        tasks = {
            "startup": ("ffmpeg", ["-version"]),
            "probe": ("ffprobe", ["-v", "error", "-show_streams", "-of", "json", clip]),
            "decode": ("ffmpeg", ["-v", "error", "-i", clip, "-an", "-f", "null", "-"]),
        }
        if args.extended:
            tasks["scale"] = ("ffmpeg", ["-v", "error", "-i", clip, "-vf", "scale=640:360", "-f", "null", "-"])
            tasks["remux"] = ("ffmpeg", ["-v", "error", "-y", "-i", clip, "-c", "copy", str(Path(tmp, "out.mkv"))])
            for codec, encoder in [("vp8", "libvpx"), ("vp9", "libvpx-vp9")]:
                path = str(Path(tmp, codec + ".webm"))
                subprocess.run(["ffmpeg", "-v", "error", "-i", clip, "-c:v", encoder,
                                "-deadline", "realtime", "-cpu-used", "6", "-threads", "1", path], check=True)
                tasks[codec] = ("ffmpeg", ["-v", "error", "-i", path, "-an", "-f", "null", "-"])
        result = {"machine": platform.machine(), "kernel": platform.release(),
                  "cpu": next((s.split(":", 1)[1].strip() for s in Path("/proc/cpuinfo").read_text().splitlines()
                               if s.startswith("model name")), "unknown"),
                  "reference": subprocess.check_output(["ffmpeg", "-version"], text=True).splitlines()[0],
                  "bytes": {p: (args.ours / p).stat().st_size for p in ("ffmpeg", "ffprobe")}}
        for task, (tool, params) in tasks.items():
            reference = [tool] + (["-threads", "1", "-filter_threads", "1"] if task not in ("startup", "probe") else [])
            commands = {"reference": reference + params, "rattle": [args.ours / tool, *params]}
            if task in ("decode", "vp8", "vp9"):
                # Do the full decode outside the timed loop. A fast early exit
                # must never be reported as 90 frames of throughput.
                def digest(cmd):
                    return subprocess.check_output(cmd[:-2] + ["md5", "-"], timeout=120).strip()
                expected = digest(commands["reference"])
                if not expected.startswith(b"MD5=") or digest(commands["rattle"]) != expected:
                    raise ValueError(f"{task} decoded output mismatch")
            records = {key: [] for key in commands}
            for i in range(args.runs + 1):
                for key in (list(commands) if i % 2 else list(reversed(commands))):
                    sample = measure(commands[key])
                    if i:
                        records[key].append(sample)
            result[task] = {}
            for key, samples in records.items():
                ms = median(x["ms"] for x in samples)
                data = {"median_ms": ms, "max_kib": max(x["peak_kib"] for x in samples), "samples": samples}
                if task in ("decode", "vp8", "vp9", "scale"):
                    data["fps"] = 90000 / ms
                result[task][key] = data
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
