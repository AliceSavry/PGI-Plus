"""Watch the published Risk Plus desktop releases for this platform."""

import sys
from pathlib import Path
from functools import partial

import runtime_paths

try:
    from updates import latest_version, open_update_check, parse_version, start_update_checks
except ModuleNotFoundError as error:
    if error.name != "updates":
        raise
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "application"))
    from updates import latest_version, open_update_check, parse_version, start_update_checks


def watch_for_updates(root):
    if not runtime_paths.IS_INSTALLED:
        return
    current = parse_version(runtime_paths.VERSION)
    if current is None:
        return
    asset = {
        "win32": "RiskPlus-Windows-Setup.exe",
        "darwin": "RiskPlus-macOS.dmg",
    }.get(sys.platform, "RiskPlus-Chromebook-Autonome.deb")
    lookup = partial(
        latest_version,
        "https://api.github.com/repos/AliceSavry/PGI-Plus/releases?per_page=30",
        "risk-plus-v",
        channel_prerelease=True,
        required_asset=asset,
    )
    start_update_checks(
        root, current=current, product="Risk Plus", get_version=lookup,
        download_page="https://alicesavry.github.io/PGI-Plus/#risk-plus",
    )
