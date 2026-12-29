"""Build a minimal source archive and verify its actual detached Factor CLI."""
import argparse
import hashlib
import io
import itertools
import pathlib
import subprocess
import tarfile
import tempfile

FILES = (
    "LICENSE",
    "tests/timestamp-controls.factor",
    "venturi/common/types/types.factor",
    "venturi/common/utils/utils.factor",
    "venturi/packaging/timeline/timeline.factor",
    "venturi/packaging/duration-preview/duration-preview.factor",
)
VOCAB = "venturi.packaging.duration-preview"


def archive_from_head(repo):
    return subprocess.check_output(
        ["git", "archive", "--format=tar", "HEAD", "--", *FILES], cwd=repo
    )


def unpack_and_verify(repo, data, destination):
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        members = archive.getmembers()
        actual = [item.name for item in members if not item.isdir()]
        if sorted(actual) != sorted(FILES):
            raise RuntimeError(f"Unexpected archive content: {actual}")
        for item in members:
            if item.isdir():
                continue
            if not item.isfile():
                raise RuntimeError(f"Non-regular archive file: {item.name}")
            payload = archive.extractfile(item).read()
            expected = subprocess.check_output(
                ["git", "show", f"HEAD:{item.name}"], cwd=repo
            )
            if payload != expected:
                raise RuntimeError(f"Archive blob differs from HEAD: {item.name}")
            target = destination / item.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)


def expected_receipt(src, dst, origin, durations):
    # Literal absolute endpoints, not the native incremental carry recurrence.
    source_endpoints = list(itertools.accumulate(durations, initial=origin))
    target_endpoints = [endpoint * dst // src for endpoint in source_endpoints]
    target = [b - a for a, b in zip(target_endpoints, target_endpoints[1:])]

    def seq_text(items):
        return "[" + ",".join(map(str, items)) + "]"

    return (
        f"venturi.duration-partition.v1 source-scale={src} target-scale={dst} "
        f"source-origin={origin} target-origin={target_endpoints[0]} "
        f"source={seq_text(durations)} target={seq_text(target)} "
        f"source-end={source_endpoints[-1]} target-end={target_endpoints[-1]} "
        "verified=true\n"
    )


def check_cli(binary, extracted, work):
    # Factor 0.102 skips custom -roots when user-init is disabled.
    # The caller mounts only the isolated archive under the standard work root.
    base = [str(binary), "-no-user-init"]
    expected_controls = (
        "1280 exact literal partition controls",
        "5120 offset, split and merge partition controls",
        "320 exact inverse endpoint preimages",
        "1280 independent receipt replays",
        "actual preview main prints the exact canonical receipt",
    )
    controls = subprocess.run(
        base + [str(extracted / "tests/timestamp-controls.factor")],
        cwd=work, text=True, capture_output=True, timeout=60,
    )
    if controls.returncode:
        raise RuntimeError(
            f"Detached controls exited {controls.returncode}: "
            f"{controls.stdout!r} {controls.stderr!r}"
        )
    for label in expected_controls:
        if label not in controls.stdout:
            raise RuntimeError(f"Missing native detached control: {label}")
    print("Detached native controls:", ", ".join(expected_controls))

    cases = [
        (3, 2, 0, [1, 1, 1]),
        (3, 2, 1, [1, 1, 1]),
        (5, 7, 3, [0, 7, 0, 1, 2]),
        (1001, 30000, 9007199254740993, [1, 2, 3]),
        (7, 3, 5, [0, 0, 0]),
        (1, 1, 42, [1, 2, 3, 4]),
    ]
    for src, dst, origin, durations in cases:
        args = [str(v) for v in (src, dst, origin, *durations)]
        result = subprocess.run(
            base + [f"-run={VOCAB}", *args],
            cwd=work, text=True, capture_output=True, timeout=30,
        )
        if result.returncode:
            raise RuntimeError(
                f"Detached invocation exited {result.returncode}: "
                f"{result.stdout!r} {result.stderr!r}"
            )
        expected = expected_receipt(src, dst, origin, durations)
        if result.stdout != expected:
            raise RuntimeError(
                f"Detached receipt mismatch for {args}: "
                f"{result.stdout!r} versus {expected!r}"
            )
        print("Detached canonical CLI receipt:", expected.strip())

    invalid = [
        ["3", "2", "0"], ["0", "2", "0", "1"], ["3", "2", "0", "-1"],
        ["3", "2", "0", "bad"], ["3", "2", "0", "1.5"],
        ["3", "2", "-1", "1"],
    ]
    for args in invalid:
        result = subprocess.run(
            base + [f"-run={VOCAB}", *args],
            cwd=work, text=True, capture_output=True, timeout=30,
        )
        if result.returncode == 0 or "verified=true" in result.stdout:
            raise RuntimeError(f"Malformed detached CLI input accepted: {args}")
    print(f"{len(cases)} exact process receipts; {len(invalid)} invalid invocations rejected")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--factor", required=True, type=pathlib.Path)
    parser.add_argument("--output", required=True, type=pathlib.Path)
    args = parser.parse_args()
    repo = pathlib.Path(__file__).resolve().parent.parent
    binary = args.factor.resolve()
    output = args.output.resolve()
    link = binary.parent / "work/venturi"
    if link.exists() or link.is_symlink():
        raise RuntimeError("Factor still has a checkout-linked Venturi vocabulary")
    first = archive_from_head(repo)
    if first != archive_from_head(repo):
        raise RuntimeError("Source archive is not reproducible")
    with tempfile.TemporaryDirectory(prefix="venturi-detached-") as folder:
        staging = pathlib.Path(folder)
        if staging.is_relative_to(repo):
            raise RuntimeError("Detached root unexpectedly lies inside repository")
        extracted = staging / "source"
        extracted.mkdir()
        work = staging / "run"
        work.mkdir()
        unpack_and_verify(repo, first, extracted)
        detached_vocab = extracted / "venturi"
        link.symlink_to(detached_vocab, target_is_directory=True)
        try:
            if link.resolve(strict=True) != detached_vocab.resolve(strict=True):
                raise RuntimeError("Factor work root did not resolve to detached source")
            check_cli(binary, extracted, work)
        finally:
            link.unlink()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(first)
    print(f"Verified {len(FILES)} exact source blobs; archive "
          f"{len(first)} bytes sha256={hashlib.sha256(first).hexdigest()}")


if __name__ == "__main__":
    main()
