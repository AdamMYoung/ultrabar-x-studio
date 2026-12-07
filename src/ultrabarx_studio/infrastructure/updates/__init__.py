"""Adapters for finding and installing updates."""

from ultrabarx_studio.infrastructure.updates.assets import installer_asset_name
from ultrabarx_studio.infrastructure.updates.attestation import (
    GitHubAttestationVerifier,
    verifier_problem,
)
from ultrabarx_studio.infrastructure.updates.channel import detect_channel
from ultrabarx_studio.infrastructure.updates.download import AssetDownloader, parse_checksums
from ultrabarx_studio.infrastructure.updates.github import REPOSITORY, GitHubReleaseSource

__all__ = [
    "REPOSITORY",
    "AssetDownloader",
    "GitHubAttestationVerifier",
    "GitHubReleaseSource",
    "detect_channel",
    "installer_asset_name",
    "parse_checksums",
    "verifier_problem",
]
