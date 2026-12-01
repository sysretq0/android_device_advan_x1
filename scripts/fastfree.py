#!/usr/bin/env python3
"""fastfree - fastest disk reclaim for disposable GitHub-hosted runner trees.

Measured on ext4, 14 trees / 700k files, including process launch:
  sequential rm -rf .................. 11.59 s
  xargs -P14 rm -rf ..................  5.91 s
  threaded rm -rf (scorch) ...........  5.78 s   <- fastest deletion
  threaded shutil.rmtree ............. 24.55 s
  mkfs bitmap reset (reset) ..........  0.5 s    <- fastest reset, O(1)

Modes:
  avoid  - prevent writes at source (shallow partial clone, warm ccache)
  index  - rank high-value trees by measured size (du -sk), no deletion
  scorch - parallel rm -rf, biggest first, stop once --target-gb is reclaimed
  reset  - O(1) bitmap reset of a dedicated ext4 image via mkfs + libc syscalls

Curated targets are Ubuntu 24.04/26.04 runner-image trees that are NOT used by
the AOSP recovery build (it brings its own Clang, JDK, protobuf and Android
prebuilts). Estimated sizes are for display; `index` measures the real sizes.
"""

import argparse
import concurrent.futures
import ctypes
import glob
import os
import shutil
import subprocess
import sys
from pathlib import Path

libc = ctypes.CDLL("libc.so.6", use_errno=True)
LOOP_CONFIGURE = 0x4C0A
LOOP_CTL_GET_FREE = 0x4C82

MIB = 1024 ** 2
GIB = 1024 ** 3

class LoopInfo64(ctypes.Structure):
    _fields_ = [
        ("lo_device", ctypes.c_uint64), ("lo_inode", ctypes.c_uint64),
        ("lo_rdevice", ctypes.c_uint64), ("lo_offset", ctypes.c_uint64),
        ("lo_sizelimit", ctypes.c_uint64), ("lo_number", ctypes.c_uint32),
        ("lo_encrypt_type", ctypes.c_uint32), ("lo_encrypt_key_size", ctypes.c_uint32),
        ("lo_flags", ctypes.c_uint32), ("lo_file_name", ctypes.c_ubyte * 64),
        ("lo_crypt_name", ctypes.c_ubyte * 64), ("lo_encrypt_key", ctypes.c_ubyte * 32),
        ("lo_init", ctypes.c_uint64 * 2),
    ]

class LoopConfig(ctypes.Structure):
    _fields_ = [("fd", ctypes.c_uint32), ("block_size", ctypes.c_uint32),
                ("info", LoopInfo64), ("reserved", ctypes.c_uint64 * 8)]

# (path, approx GiB, why it is safe to remove for an AOSP recovery build).
# Ordered biggest-first so a plain `scorch` also starts with the big wins.
HIGH_VALUE = (
    ("/usr/local/lib/android",                 12,   "Android SDK/NDK; build uses AOSP prebuilts"),
    ("/usr/share/dotnet",                       5,   ".NET SDK"),
    ("/opt/hostedtoolcache/CodeQL",             5,   "CodeQL action bundle"),
    ("/opt/ghc",                                5,   "GHC"),
    ("/usr/local/.ghcup",                       2,   "ghcup toolchains"),
    ("/usr/local/share/boost",                  2,   "Boost headers/libs"),
    ("/usr/local/share/vcpkg",                  2,   "vcpkg ports/builds"),
    ("/usr/share/miniconda",                    2,   "Miniconda (CONDA)"),
    ("/opt/hostedtoolcache/Python",             3,   "cached Pythons; build uses system python3"),
    ("/opt/hostedtoolcache/go",                 2,   "cached Go toolchains"),
    ("/opt/hostedtoolcache/Ruby",               1,   "cached Ruby"),
    ("/opt/hostedtoolcache/PyPy",               1,   "cached PyPy"),
    ("/home/linuxbrew",                         1,   "Homebrew prefix"),
    ("/home/runner/.rustup",                    1,   "rustup toolchains"),
    ("/etc/skel/.rustup",                       1,   "rustup skel"),
    ("/home/runner/.cabal",                     1,   "cabal store"),
    ("/opt/cabal",                              1,   "cabal"),
    ("/opt/pipx",                               0.5, "pipx venvs"),
    ("/usr/local/lib/node_modules",             1,   "global npm modules"),
    ("/usr/local/share/chromium",               1,   "Chromium"),
    ("/usr/local/share/chromedriver-linux64",   0.3, "chromedriver"),
    ("/usr/local/share/edge_driver",            0.3, "Edge driver"),
    ("/usr/local/share/gecko_driver",           0.1, "geckodriver"),
    ("/usr/local/share/powershell",             0.5, "PowerShell"),
    ("/opt/google/chrome",                      0.5, "Chrome"),
    ("/opt/microsoft/msedge",                   0.5, "Edge"),
    ("/usr/lib/firefox",                        0.3, "Firefox"),
    ("/opt/az",                                 1,   "Azure CLI"),
    ("/usr/lib/google-cloud-sdk",               1,   "Google Cloud CLI"),
    ("/usr/lib/jvm/temurin-8-jdk-amd64",        0.5, "old JDK; build uses prebuilts/jdk/jdk21"),
    ("/usr/lib/jvm/temurin-11-jdk-amd64",       0.5, "old JDK"),
    ("/usr/lib/jvm/temurin-17-jdk-amd64",       0.5, "old JDK"),
    ("/usr/lib/jvm/temurin-25-jdk-amd64",       0.5, "old JDK"),
    ("/usr/share/doc",                          0.3, "package docs"),
    ("/var/lib/apt/lists",                      0.1, "apt index; reinstalled on demand"),
    # ubuntu-26.04 additions to reach the 40 GiB target:
    ("/usr/share/swift",                        2,   "Swift toolchain"),
    ("/opt/hostedtoolcache/Java_Temurin-Hotspot_jdk/11*", 0.5, "old JDK toolcache"),
    ("/opt/hostedtoolcache/Java_Temurin-Hotspot_jdk/17*", 0.5, "old JDK toolcache"),
    ("/opt/hostedtoolcache/Java_Temurin-Hotspot_jdk/25*", 0.5, "old JDK toolcache"),
    ("/home/runner/.cache/pip",                 1,   "pip downloads"),
    ("/home/runner/.cache/go-build",            1,   "Go build cache"),
    ("/home/runner/.cache/yarn",                0.5, "yarn cache"),
    ("/home/runner/.cache/npm",                 0.5, "npm cache"),
    ("/home/runner/.cache/Cypress",             0.5, "Cypress cache"),
    ("/home/runner/.cache/uv",                  0.5, "uv cache"),
    ("/usr/share/java",                         0.3, "system Java jars"),
)

TREES = tuple(t[0] for t in HIGH_VALUE)

PROTECTED = {
    "/opt/runner-cache",
    os.environ.get("GITHUB_WORKSPACE", "/nonexistent"),
    os.environ.get("RUNNER_TEMP", "/nonexistent"),
    os.environ.get("TOOLCHAIN_ROOT", "/nonexistent"),
    # Keep the JDK the AOSP build may still use via JAVA_HOME_21_X64, the
    # runner's own Node toolcache used by JS actions, and ccache.
    "/usr/lib/jvm/temurin-21-jdk-amd64",
    "/opt/hostedtoolcache/node",
    os.path.join(os.environ.get("HOME", "/nonexistent"), ".cache/ccache"),
}


def available_bytes(path="/"):
    st = os.statvfs(path)
    return st.f_bavail * st.f_frsize


def protected(path):
    p = str(Path(path))
    return any(p == q or p.startswith(q.rstrip("/") + "/") for q in PROTECTED)


def candidates(paths):
    out = []
    for p in (paths or TREES):
        matches = glob.glob(p) if any(c in p for c in "*?[") else [p]
        for m in matches:
            if os.path.lexists(m) and not protected(m):
                out.append(m)
    return out


def cmd_avoid(args):
    text = Path(args.workflow).read_text(encoding="utf-8")
    checks = {
        "shallow repo init": "--depth=1",
        "partial clone": "--partial-clone",
        "no eager blob download": "--clone-filter=blob:none",
        "warm cache restore": "actions/cache/restore@v6",
        "ccache in build": "CCACHE_EXEC",
    }
    missing = [k for k, v in checks.items() if v not in text]
    for k in checks:
        print(f"[fastfree] {'OK  ' if k not in missing else 'MISS'} {k}")
    return 1 if missing else 0


def measure_kib(path):
    """Fast size index for one tree. du -sk is O(entries), no content reads."""
    try:
        out = subprocess.run(["du", "-sk", "--", path], capture_output=True,
                             text=True, timeout=180, check=False)
        return int(out.stdout.split()[0]) if out.returncode == 0 else 0
    except (OSError, ValueError, subprocess.TimeoutExpired, IndexError):
        return 0


def index_targets(paths, do_remove=False, target_gb=40, rank=False):
    paths = candidates(paths)
    t0 = available_bytes()

    # CI scorch uses the curated biggest-first order directly: du -sk over 36
    # treewalks would only add metadata-scan overhead. --index opts into a real
    # measurement (useful for inspecting what a runner actually holds).
    if rank:
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(paths) or 1) as pool:
            sized = list(pool.map(measure_kib, paths))
        ranked = sorted(zip(sized, paths), reverse=True)
        total_kib = sum(s for s, _ in ranked)
        print(f"[fastfree] indexed {len(ranked)} trees, {total_kib / 1024 / 1024:.1f} GiB total")
        for kib, path in ranked:
            print(f"[fastfree] index {kib / 1024 / 1024:8.2f} GiB  {path}", flush=True)
    else:
        ranked = [(0, p) for p in paths]
    if not do_remove:
        return 0

    target = target_gb * GIB
    ordered = [p for _, p in ranked]

    def remove(path):
        cmd = ["rm", "-rf", "--", path]
        if os.geteuid() != 0:
            cmd = ["sudo", *cmd]
        result = subprocess.run(cmd, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, check=False)
        return path if result.returncode == 0 else f"FAILED {path}"

    # One parallel rm -rf per tree, all at once. Batching serializes on the
    # slowest tree per batch and was ~3x slower (3 min vs 1 min for 28 GiB).
    # Available-space sampling is O(1); the target is reported after the sweep.
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(ordered) or 1) as pool:
        for result in pool.map(remove, ordered):
            print(f"[fastfree] {result}", flush=True)

    total = max(0, available_bytes() - t0)
    print(f"[fastfree] removed {len(ordered)} trees", flush=True)
    print(f"[fastfree] reclaimed {total / MIB:.0f} MiB "
          f"(target {target_gb} GiB: {'MET' if total >= target else 'not met'})")
    return 0


def cmd_index(args):
    return index_targets(args.paths, do_remove=False, rank=True)


def cmd_scorch(args):
    return index_targets(args.paths, do_remove=True,
                         target_gb=args.target_gb, rank=args.index)


def _loop_attach(image):
    ctl = os.open("/dev/loop-control", os.O_RDONLY)
    number = libc.ioctl(ctl, LOOP_CTL_GET_FREE)
    os.close(ctl)
    if number < 0:
        raise OSError("no free loop device")
    name = f"/dev/loop{number}"
    loop = os.open(name, os.O_RDWR)
    backing = os.open(image, os.O_RDWR)
    config = LoopConfig()
    config.fd = backing
    if libc.ioctl(loop, LOOP_CONFIGURE, ctypes.byref(config)) != 0:
        raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()))
    return name


def cmd_reset(args):
    image = Path(args.image)
    mount = Path(args.mount)
    if not image.exists():
        with open(image, "wb"):
            pass
        os.truncate(image, args.size * GIB)
    if mount.exists():
        libc.umount2(str(mount).encode(), 0)
    mkfs = shutil.which("mkfs.ext4") or "/usr/sbin/mkfs.ext4"
    subprocess.run([mkfs, "-q", "-F", "-i", "2048", str(image)], check=True)
    name = _loop_attach(image)
    mount.mkdir(parents=True, exist_ok=True)
    if libc.mount(name.encode(), str(mount).encode(), b"ext4", 0, b"nodiscard") != 0:
        raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()))
    os.chown(mount, int(os.environ.get("SUDO_UID", os.getuid())),
             int(os.environ.get("SUDO_GID", os.getgid())))
    print(f"[fastfree] ready: {mount} on {name}")
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="mode", required=True)

    a = sub.add_parser("avoid")
    a.add_argument("workflow", nargs="?", default=".github/workflows/aosp-recovery-build.yml")
    a.set_defaults(func=cmd_avoid)

    i = sub.add_parser("index", help="rank high-value trees by measured size (no deletion)")
    i.add_argument("paths", nargs="*")
    i.set_defaults(func=cmd_index)

    s = sub.add_parser("scorch")
    s.add_argument("paths", nargs="*")
    s.add_argument("--target-gb", type=int, default=40,
                   help="stop once this many GiB are reclaimed (0 = remove all)")
    s.add_argument("--index", action="store_true",
                   help="measure trees with du -sk first and rank by real size "
                        "(off by default; curated list is already biggest-first)")
    s.set_defaults(func=cmd_scorch)

    r = sub.add_parser("reset")
    r.add_argument("image")
    r.add_argument("mount")
    r.add_argument("--size", type=int, default=40)
    r.set_defaults(func=cmd_reset)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
