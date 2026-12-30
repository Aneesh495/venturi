"""Capture real Factor CLI receipts for the bounded timeline workbench."""
import hashlib
import itertools
import json
import pathlib
import subprocess
import sys

FACT = pathlib.Path(sys.argv[1]).resolve()
OUT = pathlib.Path(sys.argv[2])
CASES = [
    ("Third-tick carry", 3, 2, 0, [1, 1, 1]),
    ("Nonzero source origin", 3, 2, 1, [1, 1, 1]),
    ("Zero-length intervals", 5, 7, 3, [0, 7, 0, 1, 2]),
    ("Beyond JavaScript safe integer", 1001, 30000, 9007199254740993, [1, 2, 3]),
    ("Empty duration", 7, 3, 5, [0, 0, 0]),
    ("Identity timeline", 1, 1, 42, [1, 2, 3, 4]),
]
rows = []
for title, src, dst, origin, dur in CASES:
    points = list(itertools.accumulate(dur, initial=origin))
    mapped = [p * dst // src for p in points]
    target = [b - a for a, b in zip(mapped, mapped[1:])]
    seq = lambda a: "[" + ",".join(map(str, a)) + "]"
    expected = (f"venturi.duration-partition.v1 source-scale={src} target-scale={dst} "
                f"source-origin={origin} target-origin={mapped[0]} source={seq(dur)} "
                f"target={seq(target)} source-end={points[-1]} target-end={mapped[-1]} verified=true\n")
    output = subprocess.check_output([str(FACT), "-no-user-init",
        "-run=venturi.packaging.duration-preview", *map(str, [src, dst, origin, *dur])],
        cwd=FACT.parent, text=True, timeout=60)
    if output != expected:
        raise SystemExit(f"Native receipt does not match literal endpoint oracle: {title}")
    rows.append(dict(title=title, src=str(src), dst=str(dst), origin=str(origin),
                     durations=list(map(str, dur)), target=list(map(str, target)),
                     receipt=output, sha256=hashlib.sha256(output.encode()).hexdigest()))
OUT.write_text(json.dumps({"source":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),"cases":rows},indent=2)+"\n")
print("Six actual native Factor receipts matched the independent integer endpoint oracle.")
