import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SLN = ROOT / "SelfishNetv3.sln"
PROJECT_DIR = ROOT / "SelfishNetV3"
LIB_DIR = ROOT / "LIB"


def run(cmd, *, cwd=None, check=True):
    p = subprocess.run(cmd, cwd=str(cwd) if cwd else None, shell=False)
    if check and p.returncode != 0:
        raise SystemExit(p.returncode)
    return p.returncode


def which(exe):
    return shutil.which(exe)


def find_vswhere():
    # Typical locations (Community/BuildTools/Enterprise all use same path).
    candidates = [
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        / "Microsoft Visual Studio"
        / "Installer"
        / "vswhere.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "Microsoft Visual Studio"
        / "Installer"
        / "vswhere.exe",
    ]
    for c in candidates:
        if c.exists():
            return c
    return None


def find_msbuild():
    # Fast path: msbuild in PATH.
    p = which("msbuild.exe")
    if p:
        return Path(p)

    vswhere = find_vswhere()
    if not vswhere:
        return None

    # Ask VS for the latest MSBuild path.
    # We query installationPath, then append the standard MSBuild binary locations.
    out = subprocess.check_output(
        [
            str(vswhere),
            "-latest",
            "-products",
            "*",
            "-requires",
            "Microsoft.Component.MSBuild",
            "-property",
            "installationPath",
        ],
        text=True,
        errors="ignore",
    ).strip()
    if not out:
        return None

    install = Path(out)
    candidates = [
        install / "MSBuild" / "Current" / "Bin" / "MSBuild.exe",
        install / "MSBuild" / "15.0" / "Bin" / "MSBuild.exe",
    ]
    for c in candidates:
        if c.exists():
            return c
    return None


def build(msbuild, configuration, platform):
    if not SLN.exists():
        raise SystemExit(f"Solution not found: {SLN}")
    print(f"Building {SLN.name} ({configuration}|{platform})")
    run(
        [
            str(msbuild),
            str(SLN),
            "/m",
            f"/p:Configuration={configuration}",
            f"/p:Platform={platform}",
        ],
        cwd=ROOT,
    )


def copy_if_exists(src: Path, dst: Path):
    if src.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        return True
    return False


def copy2_with_retries(src: Path, dst: Path, *, attempts: int = 5, delay_s: float = 0.5) -> bool:
    """
    Windows can lock built .exe files while the app is running (WinError 32).
    Retry a few times; if still locked, skip instead of crashing.
    """
    dst.parent.mkdir(parents=True, exist_ok=True)
    last_err = None
    for i in range(attempts):
        try:
            shutil.copy2(src, dst)
            return True
        except PermissionError as e:
            last_err = e
            # Most common: WinError 32 (file in use)
            if i < attempts - 1:
                time.sleep(delay_s)
                continue
            break
    print(f"Warning: could not copy '{src.name}' (file locked/in use). Close the app and re-run packaging.")
    if last_err:
        print(f"  Details: {last_err}")
    return False


def collect_dist(dist_dir: Path, configuration, platform_hint):
    dist_dir.mkdir(parents=True, exist_ok=True)

    # Best-effort locate build output.
    out_candidates = []
    if platform_hint.lower() in ("x86", "win32"):
        out_candidates.append(PROJECT_DIR / "bin" / "x86" / configuration)
    if platform_hint.lower() in ("any cpu", "anycpu"):
        out_candidates.append(PROJECT_DIR / "bin" / configuration)
    out_candidates.append(PROJECT_DIR / "bin" / "x86" / configuration)
    out_candidates.append(PROJECT_DIR / "bin" / configuration)

    build_out = next((p for p in out_candidates if p.exists()), None)
    if not build_out:
        print("Warning: build output folder not found. You may need to run Visual Studio build first.")
    else:
        exe = next(build_out.glob("*.exe"), None)
        if not exe:
            print(f"Warning: no .exe found in {build_out}")
        else:
            copy2_with_retries(exe, dist_dir / exe.name)

        # Copy any DLLs produced by build.
        for dll in build_out.glob("*.dll"):
            copy2_with_retries(dll, dist_dir / dll.name, attempts=3, delay_s=0.2)

        # Copy config if present.
        for cfg in build_out.glob("*.config"):
            copy2_with_retries(cfg, dist_dir / cfg.name, attempts=3, delay_s=0.2)

    # Copy required third-party libraries (the app references these).
    if LIB_DIR.exists():
        for name in ("PcapNet.dll", "ExpandableGridView.dll", "DataGridViewNumericUpDownElements.dll"):
            src = LIB_DIR / name
            if src.exists():
                copy2_with_retries(src, dist_dir / name, attempts=3, delay_s=0.2)

        # Help files (the app looks for hlpindex.html in CWD; repo has HlpIndex.html).
        # Put a lowercase alias to match the code path.
        if (LIB_DIR / "HlpIndex.html").exists():
            copy2_with_retries(LIB_DIR / "HlpIndex.html", dist_dir / "hlpindex.html", attempts=3, delay_s=0.2)

    print(f"dist ready: {dist_dir}")


def create_desktop_shortcut(dist_dir: Path, exe_name: str, shortcut_name: str):
    exe_path = dist_dir / exe_name
    if not exe_path.exists():
        print(f"Skipping shortcut: exe not found at {exe_path}")
        return

    # Create .lnk on desktop via PowerShell + WScript.Shell
    ps = rf"""
$WshShell = New-Object -ComObject WScript.Shell
$Desktop = [Environment]::GetFolderPath('Desktop')
$Shortcut = $WshShell.CreateShortcut((Join-Path $Desktop '{shortcut_name}.lnk'))
$Shortcut.TargetPath = '{exe_path}'
$Shortcut.WorkingDirectory = '{dist_dir}'
$Shortcut.Save()
"""
    print("Creating desktop shortcut")
    run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], check=False)


def main():
    ap = argparse.ArgumentParser(description="Build + package SelfishNet as a desktop app (dist folder + Desktop shortcut).")
    ap.add_argument("--configuration", default="Release", choices=["Debug", "Release"])
    ap.add_argument("--platform", default="x86", help='MSBuild Platform, e.g. "x86" or "Any CPU"')
    ap.add_argument("--no-build", action="store_true", help="Skip build step (only collect files).")
    ap.add_argument("--dist", default=str(ROOT / "dist"), help="Dist output folder")
    ap.add_argument("--exe", default="SelfishNetv3.exe", help="Exe name to shortcut (copied into dist).")
    ap.add_argument("--shortcut-name", default="SelfishNetV3", help="Desktop shortcut name")
    args = ap.parse_args()

    dist_dir = Path(args.dist).resolve()

    if not args.no_build:
        msbuild = find_msbuild()
        if not msbuild:
            print("MSBuild not found.")
            print("Install Visual Studio (with .NET desktop development) or Visual Studio Build Tools, then re-run.")
            print("Tip: you can still run this script with --no-build if you already built the exe.")
        else:
            build(msbuild, args.configuration, args.platform)

    collect_dist(dist_dir, args.configuration, args.platform)
    create_desktop_shortcut(dist_dir, args.exe, args.shortcut_name)

    print("Done.")
    print("Notes:")
    print("- You still need Npcap installed (WinPcap-compatible mode) and run the app as Administrator.")


if __name__ == "__main__":
    main()

