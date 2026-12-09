"""Window sizing and explicit UI commands, independent of the AI model."""
import re


def companion_geometry(x: int, y: int, width: int, height: int) -> tuple[int, int, int, int]:
    margin = 16
    popup_width = min(width - margin * 2, max(540, round(width * 0.44)))
    popup_height = min(height - margin * 2, max(380, round(height * 0.55)))
    return (x + width - popup_width - margin, y + height - popup_height - margin,
            popup_width, popup_height)


def window_command(text: str) -> str | None:
    command = re.sub(r"[.!?,]+$", "", text.strip().casefold())
    command = re.sub(r"^(?:hey\s+)?amigo[,:]?\s+", "", command)
    command = re.sub(r"^please\s+", "", command)
    if command in {"expand", "expand amigo", "expand window", "open full view",
                   "show dashboard", "show workspace", "make bigger", "full view"}:
        return "expanded"
    if command in {"compact", "compact mode", "compact amigo", "make smaller",
                   "small window", "shrink amigo", "back to compact mode"}:
        return "compact"
    return None


def workspace_command(text: str) -> str | None:
    command = re.sub(r"[.!?,]+$", "", text.strip().casefold())
    command = re.sub(r"^(?:hey\s+)?amigo[,:]?\s+", "", command)
    command = re.sub(r"^please\s+", "", command)
    for page in ("today", "goals", "projects", "learning", "knowledge", "calendar"):
        if command in {f"show {page}", f"show my {page}", f"open {page}", f"open my {page}"}:
            return page
    if command == "find my notes":
        return "knowledge"
    return None
