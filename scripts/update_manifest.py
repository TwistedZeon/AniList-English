#!/usr/bin/env python3
from __future__ import annotations
import argparse, hashlib, json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "config.json").read_text())

def version_key(value: str):
    try: return tuple(int(x) for x in value.split('.'))
    except ValueError: return (0,)

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--archive', required=True)
    p.add_argument('--version', required=True)
    p.add_argument('--target-abi', required=True)
    p.add_argument('--upstream-tag', required=True)
    p.add_argument('--manifest', default=str(ROOT / 'manifest.json'))
    a = p.parse_args()
    manifest_path = Path(a.manifest)
    entries = json.loads(manifest_path.read_text()) if manifest_path.exists() else []
    if not isinstance(entries, list): raise SystemExit('manifest.json must contain a JSON array')
    guid = CONFIG['pluginGuid']
    item = next((x for x in entries if x.get('guid') == guid), None)
    if item is None:
        item = {
            'guid': guid,
            'name': CONFIG['pluginName'],
            'description': 'A community-maintained AniList plugin fork with an English-only voice actor filter.',
            'overview': 'AniList metadata provider with English-only voice actor filtering.',
            'owner': 'TwistedZeon',
            'category': 'Anime',
            'versions': []
        }
        entries.append(item)
    archive = Path(a.archive)
    digest = hashlib.md5(archive.read_bytes()).hexdigest()
    stamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z')
    # Jellyfin consumes sourceUrl as the downloadable plugin archive URL.
    # Keep the upstream source link in the changelog instead of sourceUrl.
    package_url = f'https://github.com/TwistedZeon/AniList-English/releases/download/v{a.version}/{archive.name}'
    version_entry = {
        'version': a.version,
        'changelog': f'Built from official AniList upstream {a.upstream_tag}; includes English-only voice actor filtering.',
        'targetAbi': a.target_abi,
        'sourceUrl': package_url,
        'checksum': digest,
        'timestamp': stamp,
        'repositoryName': 'TwistedZeon AniList English',
        'repositoryUrl': 'https://raw.githubusercontent.com/TwistedZeon/AniList-English/main/manifest.json'
    }
    versions = [v for v in item.get('versions', []) if v.get('version') != a.version]
    versions.append(version_entry)
    versions.sort(key=lambda v: version_key(v.get('version', '0')), reverse=True)
    item['versions'] = versions[:30]
    entries.sort(key=lambda x: x.get('name', '').casefold())
    manifest_path.write_text(json.dumps(entries, indent=4, ensure_ascii=False) + '\n')
    print(f'Updated manifest with {CONFIG["pluginName"]} {a.version}; MD5 {digest}')

if __name__ == '__main__': main()
