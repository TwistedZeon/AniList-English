# AniList English (Jellyfin plugin fork)

This repository builds an unofficial fork of the Jellyfin AniList metadata plugin. It adds an **English** voice-actor filter while retaining the upstream `Localized`, `Japanese`, and `All` choices.

- Upstream: https://github.com/jellyfin/jellyfin-plugin-anilist
- Jellyfin manifest: https://raw.githubusercontent.com/TwistedZeon/AniList-English/main/manifest.json
- Plugin name: **AniList English**
- Plugin GUID: `bdbd520e-c8c0-4ca7-8700-f1967c531054` (separate from the official plugin)
- Current compatibility fallback: Jellyfin ABI `12.1.0.0`

## How updates work

GitHub Actions checks the upstream AniList **latest release** once per day and can also be run manually. When a new upstream release is found, the workflow:

1. Checks out the exact upstream release tag.
2. Applies the small English voice-actor filter patch in `patches/`.
3. Changes the plugin's GUID and display name to identify this fork independently.
4. Builds with .NET 10.
5. Creates a ZIP and GitHub Release.
6. Updates `manifest.json`, which Jellyfin reads as a third-party plugin repository.

The workflow deliberately fails if the patch no longer applies, if it cannot safely identify the plugin GUID/name, or if it cannot derive a compatible Jellyfin ABI. It does not publish a partially patched build.

## Add this repository to Jellyfin

After the first GitHub Actions run succeeds, add this manifest URL in **Dashboard → Plugins → Repositories**:

`https://raw.githubusercontent.com/TwistedZeon/AniList-English/main/manifest.json`

Use the repository name `TwistedZeon AniList English`.

The packaged plugin sets `autoUpdate: true`, so Jellyfin can use its plugin update task to install later versions from this repository. The server still needs its normal restart cycle to load updated plugin binaries.

## One-time migration from the original AniList plugin

This fork uses a distinct GUID and name so that it does not compete with the official AniList catalog entry. It keeps the upstream assembly name (`Jellyfin.Plugin.AniList`) and therefore uses the same plugin configuration XML filename. Back up `/var/lib/jellyfin/plugins/configurations/Jellyfin.Plugin.AniList.xml` before switching. Remove the old AniList plugin through Jellyfin's dashboard (or stop Jellyfin and move its old plugin folder outside `plugins/`), then install **AniList English** from this repository. Do not delete the configuration XML.

The first release is `15.0.0.1` based on upstream `v15`. Future builds use the upstream assembly version with the final build component incremented, ensuring the fork's version is greater than the matching upstream version. If a subsequent upstream release reuses a version number, the workflow increments the fork's final component again.

## Important notes

- This is an unofficial community build, not endorsed by Jellyfin.
- AniList's language metadata must actually identify the dub actors as `English`; incomplete upstream cast data cannot be corrected by the filter.
- The build is source-based: it fetches upstream source at build time and applies the patch in this repository. The upstream source remains under its original GPL-2.0 license.
- The patch is intentionally small. A source change that invalidates it causes the workflow to fail rather than publish a broken update.
