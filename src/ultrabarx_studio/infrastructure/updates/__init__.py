"""Adapters for finding and installing updates."""

from ultrabarx_studio.infrastructure.updates.channel import detect_channel
from ultrabarx_studio.infrastructure.updates.github import REPOSITORY, GitHubReleaseSource

__all__ = ["REPOSITORY", "GitHubReleaseSource", "detect_channel"]
