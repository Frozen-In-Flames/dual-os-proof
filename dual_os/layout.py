"""Host focus-strip layout model.

Every layout reserves a strip of screen that only the host compositor can
draw. Guest surfaces are clipped below that strip in split, stacked,
floating, and fullscreen layouts, so a guest-drawn fake border or fake
split view cannot obscure or imitate the authoritative host strip.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    w: int
    h: int

    @property
    def right(self): return self.x + self.w

    @property
    def bottom(self): return self.y + self.h

    def intersects(self, other: "Rect") -> bool:
        return not (self.right <= other.x or other.right <= self.x
                    or self.bottom <= other.y or other.bottom <= self.y)

    def contains(self, other: "Rect") -> bool:
        return (self.x <= other.x and self.y <= other.y
                and self.right >= other.right and self.bottom >= other.bottom)

    def clip_to(self, bounds: "Rect") -> "Rect":
        x, y = max(self.x, bounds.x), max(self.y, bounds.y)
        r, b = min(self.right, bounds.right), min(self.bottom, bounds.bottom)
        return Rect(x, y, max(0, r - x), max(0, b - y))


@dataclass
class LayoutResult:
    strip: Rect                 # host-only, authoritative focus/device indicator
    guests: dict                # guest_id -> clipped Rect actually presented
    focused: str
    graphics_mode: str
    leases: dict                # device -> guest_id or None


def compute_layout(screen_w: int, screen_h: int, strip_px: int, mode: str,
                   guest_ids: list, focused: str, graphics_mode: str = "software",
                   leases: dict | None = None, floating: dict | None = None) -> LayoutResult:
    if mode not in ("split", "stacked", "floating", "fullscreen"):
        raise ValueError(f"unknown layout {mode!r}")
    if len(guest_ids) != 2:
        raise ValueError("exactly two guests")
    if focused not in guest_ids:
        raise ValueError("focused guest must be one of the guests")
    if strip_px < 16 or strip_px >= screen_h:
        raise ValueError("focus strip must reserve >=16px and leave guest area")

    strip = Rect(0, 0, screen_w, strip_px)
    area = Rect(0, strip_px, screen_w, screen_h - strip_px)  # guests live only here
    a, b = guest_ids

    if mode == "split":        # side by side below the strip
        half = screen_w // 2
        rects = {a: Rect(0, strip_px, half, area.h),
                 b: Rect(half, strip_px, screen_w - half, area.h)}
    elif mode == "stacked":    # one above the other below the strip
        half = area.h // 2
        rects = {a: Rect(0, strip_px, screen_w, half),
                 b: Rect(0, strip_px + half, screen_w, area.h - half)}
    elif mode == "fullscreen":  # focused guest fills the guest area; strip remains
        other = b if focused == a else a
        rects = {focused: area, other: Rect(0, strip_px, 0, 0)}
    else:  # floating: caller proposes rects; host clips them to the guest area
        proposed = floating or {}
        rects = {}
        for gid in guest_ids:
            r = proposed.get(gid, Rect(0, strip_px, screen_w // 2, area.h // 2))
            rects[gid] = r.clip_to(area)

    # Invariant, enforced not assumed: no presented guest pixel touches the strip.
    for gid, r in rects.items():
        assert not r.intersects(strip), f"guest {gid} surface intersects host strip"
        assert area.contains(r) or r.w == 0 or r.h == 0
    return LayoutResult(strip=strip, guests=rects, focused=focused,
                        graphics_mode=graphics_mode, leases=dict(leases or {}))


def guest_can_draw_over_strip(result: LayoutResult, guest_id: str, attempt: Rect) -> bool:
    """A guest may paint anything inside its own clipped surface. Painting
    over the reserved strip is impossible: the presented region is the
    intersection of the attempt with the guest's clipped rect."""
    presented = attempt.clip_to(result.guests[guest_id])
    return presented.intersects(result.strip)
