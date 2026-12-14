"""Which archive titles a channel can carry: the title is in the channel's language and state and in one of its genres.

This replaces channel_titles.csv, a random sample of titles for each channel that did not follow any rule.
"""

from __future__ import annotations


def eligible(channel: dict[str, str], title: dict[str, str]) -> bool:
    """`channel` is a row of in/channel/channels.csv, `title` a row of in/titles_regional.csv."""
    return (
        title["language"] == channel["language"]
        and title["production_state"] == channel["state"]
        and title["genre"] in channel["genres"].split("|")
    )
