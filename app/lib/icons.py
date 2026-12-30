"""The app's own icon set, drawn on a 24-unit grid. Every icon has two layers: a line drawing in the text color and
an accent part in the livery color, which moves on hover (the tire turns, the needle climbs, the flag waves)."""
from urllib.parse import quote

# name: (line layer, accent layer, what the accent does on hover)
ICONS = {
    "home": ('<path d="M3 5.5h18v8.5H3z"/><path d="M6.5 14v6.5M17.5 14v6.5M3 2.8v2.7M21 2.8v2.7"/>',
             '<circle cx="7.2" cy="9.75" r="2"/><circle cx="12" cy="9.75" r="2"/><circle cx="16.8" cy="9.75" r="2"/>', "scale(1.12)"),
    "season": ('<path d="M7 3.5h10v5.7a5 5 0 0 1-10 0z"/><path d="M7 5.2H3.8c0 3.1 1.2 5 3.6 5.2M17 5.2h3.2c0 3.1-1.2 5-3.6 5.2M12 14.2v3.3"/>',
               '<path d="M8 17.5h8l1 3.5H7z"/><path d="M11 3.5h3L11.4 13c-1-.2-1.7-.7-2.2-1.300z"/>', "translateY(-1px)"),
    "lab": ('<path d="M12 2.2 13 8.4l2 2.6v5l-1.2 4.6h-3.600L9 16v-5l2-2.600z"/><path d="M6.800 4.300h10.400M7.200 21.800h9.600"/>',
            '<rect x="3.800" y="6.200" width="3" height="4.600" rx="1"/><rect x="17.200" y="6.200" width="3" height="4.600" rx="1"/><rect x="3.400" y="14.400" width="3.400" height="5" rx="1"/><rect x="17.200" y="14.400" width="3.400" height="5" rx="1"/>', "scaleX(1.12)"),
    "drivers": ('<path d="M3.500 14.300C3.500 8.300 7.600 4.200 12.700 4.200c4.600 0 7.800 3.200 7.800 7.900v3.600c0 1.700-1.100 2.900-2.800 2.900H8.300c-2.800 0-4.800-1.600-4.800-4.300z"/><path d="M6.500 18.300v2.200h10.600"/>',
                '<path d="M11.600 9.200h8.200c.500 1.200.700 2.400.700 4.100h-7.200c-1.700 0-2.600-.900-2.500-2.300z"/>', "translateY(-1.600px)"),
    "teams": ('<path d="M2.500 19.500h19M9 19.500l1.200-6.300h3.600l1.200 6.300M7.500 6.500h9M7.500 4.500v4M16.500 4.500v4M10.700 6.500l-.300 6.700M13.300 6.500l.300 6.700"/>',
              '<rect x="2.800" y="10.200" width="4.400" height="7.400" rx="1.300"/><rect x="16.800" y="10.200" width="4.400" height="7.400" rx="1.300"/>', "scaleX(1.100)"),
    "race": ('<path d="M4.500 21.800V2.800"/><path d="M4.500 4.200c4.300-2 8.200 2 15.500 0v10c-7.300 2-11.200-2-15.500 0"/>',
             '<path d="M8.400 3.500c1.300.100 2.500.500 3.800.900v3.400c-1.300-.400-2.500-.800-3.800-.900zM16.100 4.900c1.200-.100 2.500-.300 3.900-.700v3.400c-1.400.400-2.700.600-3.900.700zM12.200 7.800c1.300.400 2.600.600 3.900.500v3.300c-1.300.100-2.600-.100-3.900-.500zM4.500 7.500c1.300-.600 2.600-.700 3.900-.600v3.300c-1.300-.100-2.600 0-3.900.600z"/>', "skewY(-5deg)"),
    "report": ('<path d="M5 2.800h10.500L19 6.300v14.900H5z"/><path d="M15.300 2.800v3.700H19M8 16.300h8M8 18.700h5"/>',
               '<path d="M8 13.800V9.500h2.200v4.300zM11 13.800V7h2.200v6.800zM14 13.800v-3h2.200v3z"/>', "translateY(-1.400px)"),
    "circuits": ('<path stroke-width="2.400" d="M6 19.800c-2.600 0-3.700-2.300-2.700-4.400L7.200 7c1.200-2.500 3.700-3 5.400-1.300l1.500 1.500c.800.800 1.800 1 2.900.700 2.300-.700 4.200 1 4 3.200-.200 2-1.800 2.900-3.600 2.900h-2.300c-1.500 0-2.100 1-1.700 2.200.600 2-.600 3.600-2.700 3.600z"/>',
                 '<path d="M7 17.300h2.300v5H7z"/>', "translateX(3px)"),
    "ratings": ('<path d="M4.300 18.800a9.300 9.300 0 1 1 15.400 0"/><path d="M4.800 11.500l1.900.700M8.400 6.500l1 1.700M15.600 6.500l-1 1.700M19.200 11.500l-1.900.700"/>',
                '<path d="M10.700 14.500 17.200 7.600l-3 8.800a2.100 2.100 0 1 1-3.500-1.900z"/>', "rotate(24deg)"),
    "strategy": ('<circle cx="12" cy="12" r="9.300"/><circle cx="12" cy="12" r="3.900"/><path d="M12 8.100V4.900M12 19.100v-3.200M8.100 12H4.900M19.100 12h-3.200" stroke-width="1"/>',
                 '<path d="M5.700 8.400A7.300 7.300 0 0 1 18.300 8.400" fill="none" stroke="#000" stroke-width="2.100"/><path d="M5.700 15.600a7.300 7.300 0 0 0 12.600 0" fill="none" stroke="#000" stroke-width="2.100"/>', "rotate(180deg)"),
    "about": ('<path d="M3 3.500v17h18.500"/><path d="M3 15h1.500M3 9.500h1.500" />',
              '<path d="M6 16.500l3-8 3 5.500 3-9 4.500 10.500" fill="none" stroke="#000" stroke-width="2.300" stroke-linejoin="round" stroke-linecap="round"/>', "scaleY(1.150)"),
    "livery": ('<path d="M6.500 4h14l-3 16h-14z"/>', '<path d="M10.500 4h3.500l-3 16H7.500zM15.700 4h1.600l-3 16h-1.600z"/>', "translateX(2px)"),
}


def _svg(body: str, stroke: str, fill: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="{fill}" stroke="{stroke}" stroke-width="1.500" '
            f'stroke-linejoin="round" stroke-linecap="round">{body}</svg>')


def uris(name: str) -> tuple[str, str]:
    """The two layers as CSS mask images."""
    line, accent, _ = ICONS[name]
    return tuple('url("data:image/svg+xml,' + quote(s, safe="/:=,;'()") + '")'
                 for s in (_svg(line, "#000", "none"), _svg(accent, "none", "#000")))


def inline(name: str, cls: str = "ic") -> str:
    line, accent, _ = ICONS[name]
    return (f'<svg class="{cls}" viewBox="0 0 24 24" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.200" stroke-linejoin="round" '
            f'stroke-linecap="round">{line}</g><g class="ac" fill="var(--livery)">{accent.replace("#000", "var(--livery)")}</g></svg>')
