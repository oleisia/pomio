from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    name: str
    kind: str = "css"
    asset: str | None = None
    thumbnail: str | None = None


DEFAULT_BACKGROUND = "sakura-garden"
THEMES = {
    DEFAULT_BACKGROUND: Theme("Sakura Garden"),
    "forest-retreat": Theme("Forest Retreat"),
    "golden-hour": Theme("Golden Hour"),
    "midnight": Theme("Midnight"),
}
