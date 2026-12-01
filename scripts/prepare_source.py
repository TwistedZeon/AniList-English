#!/usr/bin/env python3
"""Apply the proven English filter and assign this fork a distinct Jellyfin identity."""
from __future__ import annotations
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "config.json").read_text())
ORIGINAL_GUID = "1bd22884-44be-40f3-ad95-fc4a7834ba2c"
CUSTOM_GUID = CONFIG["pluginGuid"]
CUSTOM_NAME = CONFIG["pluginName"]


def fail(message: str) -> None:
    raise SystemExit(f"ERROR: {message}")


def version_tuple(value: str) -> tuple[int, int, int, int]:
    parts = value.strip().split(".")
    if not 2 <= len(parts) <= 4 or any(not p.isdigit() for p in parts):
        fail(f"Unsupported version value: {value!r}")
    nums = [int(p) for p in parts]
    nums += [0] * (4 - len(nums))
    return tuple(nums)  # type: ignore[return-value]


def version_text(value: tuple[int, int, int, int]) -> str:
    return ".".join(str(x) for x in value)


def collect_xml_properties(source: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for path in list(source.rglob("*.props")) + list(source.rglob("*.targets")) + list(source.rglob("*.csproj")):
        try:
            root = ET.parse(path).getroot()
        except (ET.ParseError, OSError):
            continue
        for group in root:
            if group.tag.endswith("PropertyGroup"):
                for node in group:
                    name = node.tag.split("}")[-1]
                    if node.text and node.text.strip():
                        result[name] = node.text.strip()
    return result


def resolve_msbuild(value: str, props: dict[str, str]) -> str:
    for _ in range(8):
        match = re.search(r"\$\(([^)]+)\)", value)
        if not match:
            return value
        key = match.group(1)
        if key not in props:
            fail(f"Cannot resolve MSBuild property $({key}) for Jellyfin ABI")
        value = value[:match.start()] + props[key] + value[match.end():]
    fail(f"Too many nested MSBuild properties while resolving {value!r}")


def find_target_abi(source: Path, props: dict[str, str]) -> str:
    controller_candidates: list[str] = []
    browser_candidates: list[str] = []
    for path in list(source.rglob("*.csproj")) + list(source.rglob("*.props")):
        try:
            root = ET.parse(path).getroot()
        except (ET.ParseError, OSError):
            continue
        for node in root.iter():
            if not node.tag.endswith(("PackageReference", "PackageVersion")):
                continue
            include = node.attrib.get("Include") or node.attrib.get("Update") or ""
            normalized_include = include.lower()
            if normalized_include not in {"jellyfin.controller", "mediabrowser.common"}:
                continue
            raw = node.attrib.get("Version")
            if not raw:
                version_node = next((c for c in node if c.tag.endswith("Version")), None)
                raw = version_node.text.strip() if version_node is not None and version_node.text else None
            if raw:
                resolved = resolve_msbuild(raw, props)
                if normalized_include == "jellyfin.controller":
                    controller_candidates.append(resolved)
                else:
                    browser_candidates.append(resolved)
    # Jellyfin.Controller is authoritative; use MediaBrowser.Common only for older project layouts.
    candidates = controller_candidates or browser_candidates
    numeric = []
    for candidate in candidates:
        if re.fullmatch(r"\d+(?:\.\d+){1,3}", candidate):
            numeric.append(candidate)
    if numeric:
        # Jellyfin.Controller and MediaBrowser.Common should agree on their major/minor ABI.
        versions = [version_tuple(v) for v in numeric]
        major_minor = {(v[0], v[1]) for v in versions}
        if len(major_minor) != 1:
            fail(f"Conflicting Jellyfin package ABI references found: {numeric}")
        v = max(versions)
        return f"{v[0]}.{v[1]}.0.0"
    # Do not silently guess after the upstream project changes. The fallback is explicitly
    # pinned to the ABI that this user's currently working Jellyfin 12.1 server uses.
    fallback = CONFIG["targetAbiFallback"]
    print(f"WARNING: Could not derive Jellyfin package version; using configured ABI {fallback}", file=sys.stderr)
    return fallback


def main() -> None:
    if len(sys.argv) != 3:
        fail("Usage: prepare_source.py SOURCE_DIR LAST_PLUGIN_VERSION_FILE")
    source = Path(sys.argv[1]).resolve()
    last_version_file = Path(sys.argv[2])
    if not source.is_dir():
        fail(f"Source folder does not exist: {source}")

    patch_file = ROOT / "patches/anilist-english-filter.patch"
    subprocess.run(["git", "-C", str(source), "apply", "--check", str(patch_file)], check=True)
    subprocess.run(["git", "-C", str(source), "apply", str(patch_file)], check=True)

    cs_files = list(source.rglob("*.cs"))

    # The official GUID is referenced both by the server-side Plugin.Id property and
    # by the embedded configPage.html JavaScript (ApiClient.getPluginConfiguration).
    # Replacing only C# would give the fork a new identity while leaving its settings
    # page calling the official plugin GUID. Replace it in all relevant text assets.
    text_suffixes = {".cs", ".html", ".js", ".json", ".xml"}
    guid_replacements = 0
    guid_files: list[Path] = []
    for path in source.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in text_suffixes:
            continue
        if any(part in {".git", "bin", "obj"} for part in path.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (UnicodeDecodeError, OSError):
            continue
        count = text.count(ORIGINAL_GUID)
        if count:
            path.write_text(text.replace(ORIGINAL_GUID, CUSTOM_GUID), encoding="utf-8")
            guid_replacements += count
            guid_files.append(path)

    if not any(path.suffix.lower() == ".cs" for path in guid_files):
        fail("Could not find the official AniList GUID in C# source; refusing to build with an unmodified server-side identity")
    if not any(path.suffix.lower() in {".html", ".js"} for path in guid_files):
        fail("Could not find the official AniList GUID in the configuration UI assets; refusing to build with a potentially broken settings page")

    # Fail closed if a relevant text asset still contains the upstream GUID.
    remaining_guid_files = []
    for path in source.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in text_suffixes:
            continue
        if any(part in {".git", "bin", "obj"} for part in path.parts):
            continue
        try:
            if ORIGINAL_GUID in path.read_text(encoding="utf-8-sig"):
                remaining_guid_files.append(str(path.relative_to(source)))
        except (UnicodeDecodeError, OSError):
            continue
    if remaining_guid_files:
        fail("Official GUID remains in source/UI files after replacement: " + ", ".join(remaining_guid_files))
    print("Replaced official plugin GUID in: " + ", ".join(str(p.relative_to(source)) for p in guid_files))

    name_pattern = re.compile(r"(public\s+override\s+string\s+Name\s*=>\s*)([^;]+)(;)")
    name_matches = []
    for path in cs_files:
        text = path.read_text(encoding="utf-8-sig")
        matches = list(name_pattern.finditer(text))
        if matches:
            name_matches.append((path, text, matches))
    if len(name_matches) != 1 or len(name_matches[0][2]) != 1:
        fail(f"Expected one plugin Name expression-bodied property; found {sum(len(x[2]) for x in name_matches)}")
    path, text, _ = name_matches[0]
    text = name_pattern.sub(r'\1"' + CUSTOM_NAME + r'"\3', text, count=1)
    path.write_text(text, encoding="utf-8")

    # The display name contains a space ("AniList English"), but the upstream
    # GetHttpClient method also uses Name as an HTTP User-Agent product token.
    # ProductInfoHeaderValue rejects whitespace in that token, which prevents
    # every AniList API request. Keep the friendly display name while assigning
    # a valid, stable product token to the User-Agent header.
    plugin_cs = source / "Jellyfin.Plugin.AniList" / "Plugin.cs"
    if not plugin_cs.exists():
        fail("Could not find Jellyfin.Plugin.AniList/Plugin.cs for User-Agent fix")
    plugin_text = plugin_cs.read_text(encoding="utf-8-sig")
    user_agent_pattern = re.compile(
        r"new\s+ProductInfoHeaderValue\s*\(\s*Name\s*,\s*Version\.ToString\(\)\s*\)"
    )
    plugin_text, user_agent_count = user_agent_pattern.subn(
        'new ProductInfoHeaderValue("AniListEnglish", Version.ToString())',
        plugin_text,
        count=1,
    )
    if user_agent_count != 1:
        fail(
            "Expected exactly one ProductInfoHeaderValue(Name, Version.ToString()) "
            f"call in Plugin.cs for the User-Agent fix; found {user_agent_count}"
        )
    plugin_cs.write_text(plugin_text, encoding="utf-8")
    print("Set HTTP User-Agent product token to AniListEnglish (display name remains AniList English)")

    # Parse the upstream assembly version then reserve the fourth component for this fork.
    props_file = source / "Directory.Build.props"
    if not props_file.exists():
        fail("Upstream Directory.Build.props was not found")
    props_text = props_file.read_text(encoding="utf-8-sig")
    version_match = re.search(r"<Version>\s*([^<]+)\s*</Version>", props_text)
    if not version_match:
        fail("Could not find upstream <Version> in Directory.Build.props")
    upstream_version = version_tuple(version_match.group(1))
    candidate = (upstream_version[0], upstream_version[1], upstream_version[2], upstream_version[3] + 1)
    if last_version_file.exists():
        previous_raw = last_version_file.read_text().strip()
        if previous_raw and previous_raw != "none":
            previous = version_tuple(previous_raw)
            if candidate <= previous:
                candidate = (previous[0], previous[1], previous[2], previous[3] + 1)
    plugin_version = version_text(candidate)

    for tag in ("Version", "AssemblyVersion", "FileVersion"):
        props_text, n = re.subn(fr"<{tag}>\s*[^<]+\s*</{tag}>", f"<{tag}>{plugin_version}</{tag}>", props_text, count=1)
        if n != 1:
            fail(f"Could not update <{tag}> in Directory.Build.props")
    props_file.write_text(props_text, encoding="utf-8")

    # Keep the v15 dependency downgrade fix; apply it only if this upstream source has the direct reference.
    project = source / "Jellyfin.Plugin.AniList" / "Jellyfin.Plugin.AniList.csproj"
    if not project.exists():
        fail("AniList project file was not found")
    project_text = project.read_text(encoding="utf-8-sig")
    di_pattern = re.compile(r'(<PackageReference\b(?=[^>]*\bInclude=["\']Microsoft\.Extensions\.DependencyInjection["\'])[^>]*?\bVersion=["\'])[^"\']+(["\'][^>]*>)')
    project_text, di_count = di_pattern.subn(r'\g<1>10.0.14\g<2>', project_text, count=1)
    if di_count == 1:
        project.write_text(project_text, encoding="utf-8")
    elif "Microsoft.Extensions.DependencyInjection" in project_text:
        fail("Found DependencyInjection reference but could not safely pin its version")

    target_abi = find_target_abi(source, collect_xml_properties(source))
    output_file = Path(os.environ.get("GITHUB_OUTPUT", "/dev/stdout"))
    with output_file.open("a", encoding="utf-8") as f:
        f.write(f"plugin_version={plugin_version}\n")
        f.write(f"target_abi={target_abi}\n")
        f.write(f"upstream_version={version_text(upstream_version)}\n")
    print(f"Prepared AniList English {plugin_version} from upstream {version_text(upstream_version)}")
    print(f"Custom GUID: {CUSTOM_GUID}")
    print(f"Jellyfin target ABI: {target_abi}")

if __name__ == "__main__":
    main()
