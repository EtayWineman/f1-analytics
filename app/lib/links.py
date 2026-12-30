"""Shareable links: what is selected on a page lives in the address, so opening the link restores the exact view.

Call one of the functions below just before creating a widget with the same key, and leave the widget's own
default out. Addresses use stable ids (driver=max-verstappen), never display text, so links survive label changes.
Selections that identify the view are always written; settings are written only when they differ from the default.
Unknown or outdated values in a link are ignored, and the default is used.
"""
from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlencode

import streamlit as st

_RUN = "_links_run"      # session key: what this run has registered
_PAGE, _LAND, _BAR, _OUT = "_links_page", "_links_land", "_links_bar", "_links_out"
_KEEP = "_links_keep"    # session key: selections on this page, because Streamlit forgets a widget that a run does not draw (closed tabs)
_ACK = "_links_ack"      # session key: the address values already applied, so that Back and hand edits are noticed


def slug(v) -> str:
    text = unicodedata.normalize("NFKD", str(v)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def begin(page: str):
    ss = st.session_state
    ss[_RUN] = {}
    if ss.get(_PAGE) != page:
        ss[_PAGE], ss[_LAND], ss[_ACK], ss[_KEEP] = page, True, {}, {}


def _incoming(param: str) -> tuple[bool, str | None]:
    """(changed since we last looked, value in the address)."""
    ack = st.session_state.setdefault(_ACK, {})
    now = st.query_params.get(param)
    changed = now != ack.get(param)
    ack[param] = now
    return changed, now


def _bind(key: str, param: str, default, parse, dump, valid, always: bool, parent=None):
    changed, raw = _incoming(param)
    ss = st.session_state
    keep = ss.setdefault(_KEEP, {})
    if key not in ss and key in keep:
        ss[key] = keep[key]
    new = None
    if changed:
        new = parse(raw) if raw is not None else None
        if raw is None and key in ss:
            new = default                                   # Back to an address without this selection
    if new is not None and valid(new):
        ss[key] = new
    elif key not in ss or not valid(ss[key]) or (parent is not None and ss.get(f"_parent_{key}", parent) != parent):
        ss[key] = default
    if parent is not None:
        ss[f"_parent_{key}"] = parent
    ss.setdefault(_RUN, {})[param] = (key, default, dump, always)


def choice(key: str, param: str, options, default=None, name=None, always: bool = True, parent=None):
    """One option (selectbox, radio, segmented control, tabs). name turns an option into its address form.
    parent: when this value changes, the choice falls back to its default (a new season starts at its latest race)."""
    options, name = list(options), name or slug
    if not options:
        return
    by = {name(o): o for o in options}
    _bind(key, param, options[0] if default is None else default, lambda raw: by.get(raw, by.get(slug(raw))), name, lambda v: v in options, always, parent)


def many(key: str, param: str, options, default, limit: int = 99, name=None, always: bool = True, parent=None):
    """Several options (multiselect), comma separated."""
    options, name = list(options), name or slug
    by = {name(o): o for o in options}

    def parse(raw):
        got = [by[p] for p in dict.fromkeys(raw.split(",")) if p in by][:limit]
        return got or None
    _bind(key, param, list(default), parse, lambda v: ",".join(name(o) for o in v), lambda v: all(o in options for o in v), always, parent)


def flag(key: str, param: str, default: bool):
    _bind(key, param, default, {"yes": True, "no": False}.get, lambda v: "yes" if v else "no", lambda v: isinstance(v, bool), False)


def span(key: str, param: str, lo: int, hi: int, default: tuple[int, int]):
    """A range slider: years=2010-2026."""
    def parse(raw):
        m = re.fullmatch(r"(\d{4})-(\d{4})", raw)
        return (max(lo, int(m[1])), min(hi, int(m[2]))) if m else None
    _bind(key, param, default, parse, lambda v: f"{v[0]}-{v[1]}", lambda v: len(v) == 2 and lo <= v[0] <= v[1] <= hi, True)


def tabs(labels: list[str], key: str, param: str = "tab"):
    """Check tab.open before building a tab: only the one on screen should cost time."""
    choice(key, param, labels, always=False)
    return st.tabs(labels, key=key, on_change="rerun")


def asked(param: str) -> str | None:
    """The raw value in the address, for the rare page that must look ahead (is this driver outside the current grid?)."""
    return st.query_params.get(param)


def put(param: str, value: str | None):
    """Write a value that is not a widget (the 3D Lab reports its own state)."""
    st.session_state.setdefault(_RUN, {})[param] = (None, None, lambda _: value, value is not None)


def outside(params: list[str]) -> dict | None:
    """For state kept outside Streamlit's widgets: the address values if any changed since we last looked, else None."""
    got = {p: _incoming(p) for p in params}
    return {p: v for p, (_, v) in got.items() if v is not None} if any(c for c, _ in got.values()) else None


def settle():
    """This run only reports what a page restored by itself; it is not a change the visitor made."""
    st.session_state[_LAND] = True


def flush() -> str:
    """Finish the run: returns the complete query string of the current view (for Copy link), and updates the address
    bar if the visitor changed something. Landing on an address never rewrites it: every rewrite adds a history entry,
    and rewriting on arrival would trap the browser's Back button on the page."""
    out = {}
    for param, (key, default, dump, always) in st.session_state.get(_RUN, {}).items():
        v = st.session_state.get(key, default) if key else None
        if key:
            st.session_state.setdefault(_KEEP, {})[key] = v
            if v is None:
                continue
        if always or (key and v != default):
            text = dump(v)
            if text:
                out[param] = text
    now = st.query_params.to_dict()
    landed = st.session_state.pop(_LAND, False) or now != st.session_state.get(_BAR)
    if not landed and out != st.session_state.get(_OUT) and out != now:
        st.query_params.from_dict(out)
        now = out
        st.session_state[_ACK] = dict(out)
    st.session_state[_BAR], st.session_state[_OUT] = dict(now), out
    return urlencode(out, safe=",")
