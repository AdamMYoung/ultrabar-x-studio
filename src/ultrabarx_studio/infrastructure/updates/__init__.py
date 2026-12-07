"""Adapters for finding and installing updates."""

from ultrabarx_studio.infrastructure.updates.channel import detect_channel
from ultrabarx_studio.infrastructure.updates.download import AssetDownloader, parse_checksums
from ultrabarx_studio.infrastructure.updates.github import REPOSITORY, GitHubReleaseSource

__all__ = [
    "REPOSITORY",
    "AssetDownloader",
    "GitHubReleaseSource",
    "detect_channel",
    "parse_checksums",
]
