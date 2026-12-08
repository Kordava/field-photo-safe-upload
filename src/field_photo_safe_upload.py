"""Resume photo transfers to a no-overwrite local archive simulator."""
import argparse
import hashlib
import json
import os
import shutil
import stat
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile


def inventory(folder):
    """Read signatures for regular files and fail on an unreadable inventory."""
    result = {}
    for path in sorted(folder.iterdir()):
        if path.name.startswith(".upload-"):
            continue
        if not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError(f"inventory contains a non-regular file: {path.name}")
        with path.open("rb") as stream:
            result[path.name] = hashlib.file_digest(stream, "sha256").hexdigest()
    return result


def publish(source, destination):
    """Publish a complete file exclusively without replacing a raced-in name."""
    staged = None
    try:
        with NamedTemporaryFile(dir=destination.parent, prefix=".upload-", delete=False) as upload:
            staged = Path(upload.name)
            with source.open("rb") as original:
                shutil.copyfileobj(original, upload)
        os.link(staged, destination)
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)


def sync(local, server, simulated_failure):
    """Compare inventories and upload only missing remote names."""
    try:
        remote = inventory(server)
    except (OSError, ValueError) as error:
        raise ValueError(f"server inventory unavailable: {error}") from error
    source = inventory(local)
    report = {"identical": [], "conflicts": [], "uploaded": [], "pending": []}
    for name, signature in source.items():
        if name in remote:
            report["identical" if remote[name] == signature else "conflicts"].append(name)
            continue
        try:
            if name == simulated_failure:
                raise OSError("simulated upload error")
            publish(local / name, server / name)
        except FileExistsError:
            report["conflicts"].append(name)
        except OSError:
            report["pending"].append(name)
        else:
            report["uploaded"].append(name)
    return report


def main():
    """Reconcile the source and simulator directories and report each outcome."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("local", type=Path)
    parser.add_argument("server", type=Path)
    parser.add_argument("--simulate-failure")
    args = parser.parse_args()
    try:
        if args.local.resolve() == args.server.resolve():
            raise ValueError("use two distinct directories")
        print(json.dumps(sync(args.local, args.server, args.simulate_failure)))
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2
    return 0
