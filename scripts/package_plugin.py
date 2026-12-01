#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, shutil, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "config.json").read_text())

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--publish", required=True)
    p.add_argument("--version", required=True)
    p.add_argument("--target-abi", required=True)
    p.add_argument("--upstream-tag", required=True)
    p.add_argument("--output-dir", required=True)
    a = p.parse_args()
    publish = Path(a.publish)
    out = Path(a.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    dll = publish / "Jellyfin.Plugin.AniList.dll"
    if not dll.is_file() or dll.stat().st_size == 0:
        raise SystemExit("Build output is missing Jellyfin.Plugin.AniList.dll")
    for item in publish.iterdir():
        dest = out / item.name
        if item.is_dir(): shutil.copytree(item, dest, dirs_exist_ok=True)
        else: shutil.copy2(item, dest)
    meta = {
        "guid": CONFIG["pluginGuid"],
        "name": CONFIG["pluginName"],
        "version": a.version,
        "targetAbi": a.target_abi,
        "owner": "TwistedZeon",
        "overview": "AniList metadata provider with English-only voice actor filtering.",
        "description": "A community-maintained AniList plugin fork that adds an English-only voice actor language filter.",
        "category": "Anime",
        "status": "Active",
        "autoUpdate": True,
        "assemblies": ["Jellyfin.Plugin.AniList.dll"]
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    archive = out.parent / f"AniList-English_{a.version}.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for file in sorted(out.rglob("*")):
            if file.is_file(): zf.write(file, file.relative_to(out))
    print(f"Package: {archive}")

if __name__ == "__main__": main()
