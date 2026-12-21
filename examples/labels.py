"""Small repository fixture for the search command."""


def normalize_label(label: str) -> str:
    """Trim whitespace and normalize a label to lowercase."""
    return " ".join(label.lower().split())


def format_title(title: str) -> str:
    """Format an issue title for display."""
    return title.strip().capitalize()
