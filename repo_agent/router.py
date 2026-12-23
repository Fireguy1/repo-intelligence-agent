"""Recognize the request forms supported by the local repository tools."""

import re
from typing import Literal, NotRequired, TypedDict


IntentName = Literal["blocked", "query_issues", "repeat_match", "search_code", "issue_summary", "preview_draft", "help"]


class Intent(TypedDict):
    name: IntentName
    argument: str
    origin: NotRequired[str]


def route_request(request: str) -> Intent:
    request = request.strip()
    draft = re.fullmatch(
        r"(?:draft|prepare) (?:an? )?(?:github )?issue(?: (?:for|about|titled))?\s*:\s*(.+)"
        r"|(?:draft|prepare) (?:an? )?(?:github )?issue (?:for|about|titled)\s+(.+)",
        request,
        flags=re.IGNORECASE,
    )
    if draft:
        return {"name": "preview_draft", "argument": draft.group(1) or draft.group(2)}

    summary = re.fullmatch(
        r"(?:count|summarize) (?:the )?(?:sample )?issues(?: by (status|label))?\??",
        request,
        flags=re.IGNORECASE,
    )
    if summary:
        return {"name": "issue_summary", "argument": (summary.group(1) or "status").lower()}

    lookup = re.fullmatch(
        r"(?:find|search for|look up) (?:the )?(?:function |class |symbol )?(.+)",
        request,
        flags=re.IGNORECASE,
    )
    if lookup:
        return {"name": "search_code", "argument": lookup.group(1).strip()}

    return {"name": "help", "argument": ""}
