"""Reads a request such as "modern, under 80,000, no tiles" into a checked Brief.

Money, parts and materials follow rules, because they must be exact. Style is matched by meaning with a small local
model, because people describe it in endless ways. An optional reader based on Claude returns the same Brief
(see llm_reader.py). Neither reader sees or writes a price: every cost comes from the calculator.
"""

import json
import re
from functools import lru_cache
from typing import Literal

import numpy as np
from pydantic import BaseModel, Field

from app.config import APP_DIR
from app.services.ai_models import ModelUnavailable
from app.services.embeddings import embed

Look = Literal["modern", "warm", "traditional", "coastal", "industrial", "elegant"]
Part = Literal["main_wall", "feature_wall", "pillar", "parapet", "balcony", "gate", "roof_edge", "railing"]
Group = Literal[
    "paint", "stone", "slate", "sandstone", "rubble", "tile", "brick", "texture", "concrete", "wood", "louvre",
    "metal", "glass", "steel",
]  # fmt: skip
Colour = Literal[
    "white", "cream", "beige", "grey", "charcoal", "green", "light blue", "blue", "peach", "terracotta", "brown"
]


class Want(BaseModel):
    """A wish: a material, a colour or both, for one part of the house or for any part that suits it."""

    material: Group | None = None
    colour: Colour | None = None
    part: Part | None = None


class Brief(BaseModel):
    look: Look | None = None
    budget: float | None = Field(None, description="Upper limit in rupees")
    cheaper: bool = Field(False, description="Asks for a lower cost without naming a number")
    wants: list[Want] = []
    avoid: list[Group] = Field([], description="Materials that must not be used")
    only_materials: list[Group] = Field([], description="If set, nothing else may be used")
    only_parts: list[Part] = Field([], description="If set, only these parts change")
    keep_parts: list[Part] = Field([], description="Parts that stay as they are")


@lru_cache(maxsize=1)
def looks() -> dict:
    return json.loads((APP_DIR / "data" / "looks.json").read_text(encoding="utf-8"))


# --- Vocabulary ----------------------------------------------------------------------------------------------

_GROUPS: list[tuple[str, str]] = [
    ("sandstone", r"sand ?stones?"),
    ("slate", r"slates?"),
    ("rubble", r"rubble"),
    ("stone", r"stones?|stonework|cladding|patthar"),
    ("brick", r"bricks?|brickwork|eent"),
    ("tile", r"tiles?|tiled|vitrified|ceramic"),
    ("texture", r"textures?|textured|stucco|grooves?|grooved"),
    ("concrete", r"concrete|cement"),
    ("louvre", r"louvres?|louvers?|fluted|slats?"),
    ("wood", r"wood|wooden|woody|timber|lakdi"),
    ("metal", r"acp|alumini?um|metal panels?|metal sheets?|metal"),
    ("glass", r"glass"),
    ("steel", r"stainless steel|steel|iron"),
    ("paint", r"paints?|painted|painting|repaint"),
]
_PARTS: list[tuple[str, str]] = [
    ("parapet", r"parapets?(?: walls?)?|(?:upper|terrace|top) (?:walls?|floor walls?)"),
    ("feature_wall", r"(?:front )?(?:entrance|entry|porch|veranda|verandah|front door)(?: (?:walls?|area))?"),
    ("roof_edge", r"roof ?(?:edge|line)s?|fascias?|sunshades?|chajjas?|canopy|roof"),
    ("balcony", r"balcon(?:y|ies)"),
    ("pillar", r"pillars?|columns?"),
    ("railing", r"railings?|rails?|handrails?"),
    ("gate", r"gates?"),
    ("main_wall", r"(?:main |front |side |lower |outer |outside )?walls?|deewar(?:on|ein)?|plaster"),
]
_COLOURS: list[tuple[str, str]] = [
    ("charcoal", r"dark gr[ea]y|charcoal|black|anthracite"),
    ("light blue", r"(?:light|pale|sky|baby|powder) blue"),
    ("cream", r"off[- ]?white|cream|ivory"),
    ("white", r"white|safed"),
    ("beige", r"beige|sand colou?r(?:ed)?|tan"),
    ("grey", r"(?:light )?gr[ea]y"),
    ("green", r"green|sage|olive"),
    ("blue", r"blue|navy|neela"),
    ("peach", r"peach|pink|orange|coral"),
    ("terracotta", r"terracotta|red|maroon|rust"),
    ("brown", r"brown|chocolate"),
]
_MULTIPLIER = {"k": 1e3, "t": 1e3, "h": 1e3, "l": 1e5, "c": 1e7}
_AMOUNT = re.compile(r"(\d+(?:\.\d+)?)\s*(k|thousand|hazaa?r|lakhs?|lacs?|l|crores?|cr)?(?![a-z0-9])")
_CHEAPER = re.compile(
    r"\bcheap(?:er|est)?\b|\baffordable\b|\blow(?:er)?[- ](?:cost|price|budget)\b|\beconomical\b|\bbudget[- ]friendly\b"
    r"|\bsave (?:some )?money\b|\bless (?:expensive|costly|money)\b|\bnot (?:too |so |very )?(?:expensive|costly)\b"
    r"|\b(?:reduce|lower|cut|bring down) (?:the |my )?(?:cost|price|total|budget)\b|\btight budget\b|\bsast[aei]\b"
    r"|\bkam (?:paise|paisa|kharcha|budget|cost)\b|\btoo (?:expensive|costly|much money)\b"
)


def _find(vocabulary: list[tuple[str, str]], text: str) -> list[tuple[int, str]]:
    """(position, name) for every word of a vocabulary. Longer expressions win over the words inside them."""
    hits, taken = [], [False] * (len(text) + 1)
    for name, pattern in vocabulary:
        for m in re.finditer(rf"\b(?:{pattern})s?\b", text):
            if not any(taken[m.start() : m.end()]):
                hits.append((m.start(), name))
                taken[m.start() : m.end()] = [True] * (m.end() - m.start())
    return sorted(hits)


# --- Money ---------------------------------------------------------------------------------------------------

_BEFORE = re.compile(
    r"\b(?:under|below|within|less than|lower than|up ?to|max(?:imum)?|budget|around|about|more than|cap|limit|spend"
    r"|have|cost|price|rs|inr|rupees?)\b\W*(?:(?:is|of|it|to|the|at|be|a|rs|inr|not|only|around|about|total)\b\W*){0,4}$"
)
_AFTER = re.compile(r"\W*(?:rs|inr|rupees?|rupaye|budget|max|tak|ke andar|or less|total)\b")
_NOT_MONEY = re.compile(
    r"\s*-?\s*(?:sq|square|ft|feet|foot|floors?|storeys?|stor(?:y|ies)|years?|coats?|pillars?|walls?|windows?|days?"
    r"|weeks?|months?|percent|%|litres?|colou?rs?|designs?|options?|materials?|parts?|things?|tones?|shades?|sections?"
    r"|rooms?|sides?|inch(?:es)?|cm|mm|met(?:er|re)s?|people|x\b|by\b)"
)


_WORDS = {
    w: n
    for n, w in enumerate(
        "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen"
        " eighteen nineteen".split(),
        1,
    )
} | {w: 10 * n for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
_WORDS |= {"ek": 1, "dedh": 1.5, "do": 2, "dhai": 2.5, "teen": 3, "char": 4, "paanch": 5, "das": 10, "pachas": 50}
_SPOKEN = re.compile(
    rf"\b((?:(?:{'|'.join(_WORDS)}|a|half|hundred|and)[ -]+)+)(?=(?:thousand|hazaa?r|lakhs?|lacs?|crores?)\b)"
)


def _digits(text: str) -> str:
    """ "fifty thousand" -> "50 thousand", "two and a half lakh" -> "2.5 lakh"."""

    def number(m: re.Match) -> str:
        total = 0.0
        for w in re.split(r"[ -]+", m[1].strip()):
            total = total * 100 if w == "hundred" else total + (0.5 if w == "half" else _WORDS.get(w, 0))
        return f"{total or 1:g} "

    return _SPOKEN.sub(number, text)


def _budget(text: str) -> tuple[float | None, str]:
    """The spending limit, and the text without it."""
    found, last = [], None
    for m in _AMOUNT.finditer(text):
        value = float(m[1]) * (_MULTIPLIER[m[2][0]] if m[2] else 1)
        if _NOT_MONEY.match(text, m.end()):
            continue
        marked = bool(m[2] or _BEFORE.search(text[: m.start()]) or _AFTER.match(text, m.end()))
        if last and last[2] and value < last[0] and re.fullmatch(r"\s*(?:and\s+)?", text[last[1] : m.start()]):
            found[-1] = (last[0] + value, found[-1][1], m.end())  # "1 lakh 20 thousand"
            last = (last[0] + value, m.end(), m[2])
        # A small limit counts too: the answer then says that nothing fits, instead of forgetting the limit
        elif (marked and value >= 10) or value >= 5000:
            found.append((value, m.start(), m.end()))
            last = (value, m.end(), m[2])
    if not found:
        return None, text
    changed = re.search(r"\bfrom\b", text) and len(found) > 1  # "from 90,000 to 70,000"
    value = found[-1][0] if changed else max(f[0] for f in found)
    for _, a, b in reversed(found):
        text = text[:a] + " " + text[b:]
    return round(value, 2), re.sub(r"\b(?:rs|inr|rupees?|budget)\b", " ", text)


# --- Wishes and limits ---------------------------------------------------------------------------------------

_KEEP = r"\b(?:do not|don'?t|never) (?:touch|change|paint|replace|alter|cover|modify)\b|\bleave\b|\bexcept(?: for)?\b"
_NO = (
    r"\b(?:do not|don'?t|never) (?:want|use|add|put|like|need)(?: any)?\b|\b(?:hate|dislike|avoid|without|skip|exclude"
    r"|minus|bina|not|never|nothing|less|fewer|remove|drop|get rid of)\b"
)
_REPLACED = r"\b(?:instead of|rather than|in place of)\b"
_REST = (
    r"\b(?:(?:keep|leave) (?:everything else|the rest|all else|others?)|(?:everything else|the rest|all else)"
    r" (?:stays?|remains?|is fine|should stay|can stay|same))\b(?: (?:the )?(?:same|unchanged|as (?:it )?is))?"
)


def _normal(text: str) -> str:
    t = text.lower().replace("\u2019", "'").replace("\u20b9", " rs ")
    t = re.sub(r"(?<=\d),(?=\d)", "", t)
    t = re.sub(r"\brs\.", "rs ", t)
    return _digits(re.sub(r"\s+", " ", t).strip())


def _scopes(text: str) -> list[tuple[str, str]]:
    """Cut the request into (kind, words) pieces, where kind is no, keep, only or want."""
    t = re.sub(_KEEP, " keep ", text)
    t = re.sub(r"\b(?:just|nothing but|nothing else|everything in|everything with)\b", " only ", t)
    t = re.sub(_REPLACED, " replaced ", t)
    t = re.sub(_NO, " no ", t)
    scopes: list[tuple[str, str]] = []
    for piece in re.split(r"[.;,!\n]|\bbut\b|\bwhile\b|\bthen\b|\bplus\b", t):
        fresh = True
        for words in re.split(r"(?=\b(?:no|keep|only|replaced|with|use|make|add|put|give|using)\b)", piece):
            words = words.strip()
            if not words:
                continue
            first = words.split()[0]
            kind = first if first in ("no", "keep", "only", "replaced") else "want"
            if re.search(r"\b(?:nahin?|mat)\b", words):
                kind = "no"
            if words == "only" and scopes:  # "change the pillar only"
                scopes[-1] = ("only", scopes[-1][1])
                continue
            listed = _find(_GROUPS, words) and not _find(_PARTS, words) and re.search(r"\b(?:and|or)\b", words)
            if fresh and kind == "want" and scopes and scopes[-1][0] == "no" and listed:
                kind = "no"  # the end of a list: "without tiles, stone or brick"
            scopes.append((kind, words))
            fresh = False
    return scopes


# When both are named, the first word only describes the second: "wooden louvres", "slate stone", "brick tiles"
_VAGUE = (
    ("paint", None),
    ("wood", "louvre"),
    ("tile", "brick"),
    ("stone", "slate"),
    ("stone", "sandstone"),
    ("stone", "rubble"),
)


def _wishes(words: str) -> list[Want]:
    """Pair materials and colours with the part they belong to: "stone on the pillar and gate, white walls"."""
    out: list[Want] = []
    last: Want | None = None
    for chunk in re.split(r"\band\b|&|\+", words):
        materials = [n for _, n in _find(_GROUPS, chunk)]
        colours = [n for _, n in _find(_COLOURS, chunk)]
        parts = [n for _, n in _find(_PARTS, chunk)]
        for vague, exact in _VAGUE:
            if len(materials) > 1 and vague in materials and exact in (None, *materials):
                materials.remove(vague)
        if not materials and not colours:
            if last and parts and not _meaningful(chunk):
                out += [Want(material=last.material, colour=last.colour, part=p) for p in parts]
            continue
        colour = colours[0] if colours else None
        if colour and not parts and re.search(r"\b(?:house|home|building|bungalow|villa|facade|exterior)\b", chunk):
            parts = [] if materials else ["main_wall"]  # "a white house"
        for material in materials or [None]:
            for part in parts or [None]:
                last = Want(material=material, colour=colour, part=part)
                out.append(last)
    return out


def _unique(items: list) -> list:
    out = []
    for i in items:
        if i not in out:
            out.append(i)
    return out


# --- Style ---------------------------------------------------------------------------------------------------

_NAMES = {
    "modern": r"modern|contemporary",
    "warm": r"warm|cosy|cozy",
    "traditional": r"traditional|heritage",
    "coastal": r"coastal|beach",
    "industrial": r"industrial",
    "elegant": r"elegant|luxury|luxurious",
}
_FILLER = set(
    "a an the i we my our me it is in on of for to and or with by at as be so that this these those please want wants"
    " need needs like give make show do can you could would should house home look looks looking style design designs"
    " something some any kind front exterior outside facade elevation new change redesign renovate update use using add"
    " put only keep no under below within less than up upto max maximum around about more budget cost price rs rupees"
    " cheap cheaper cheapest affordable low lower economical save money total everything all whole same thing try again"
    " another option version idea suggest just nothing else ke ka ki ko mein me chahiye karo kar do dikhao ghar mera"
    " mere"
    " andar tak hai ho not too very expensive now instead also but them they its bit little anything if have get"
    " pe par lagao lagana banao bana wala wali accha kuch sab finish finishes finished what about how fewer less"
    " colour colours color colors coloured colored both rest same our your you will must also more much many near"
    " around beside next wife husband family mother father children kids live small can cannot".split()
)
MIN_SIMILARITY = 0.33


@lru_cache(maxsize=1)
def _anchors() -> tuple[list[str], np.ndarray]:
    keys = [k for k, v in looks().items() for _ in v["phrases"]]
    return keys, embed([p for v in looks().values() for p in v["phrases"]])


def _meaningful(text: str) -> str:
    """The words that could describe a style: no parts, materials, colours or everyday words."""
    for vocabulary in (_PARTS, _GROUPS, _COLOURS):
        for _, pattern in vocabulary:
            text = re.sub(rf"\b(?:{pattern})s?\b", " ", text)
    return " ".join(w for w in re.findall(r"[a-z]{3,}", text) if w not in _FILLER)


def match_look(text: str, by_meaning: bool = True) -> tuple[str | None, str, float]:
    """(look, how it was found, similarity). `text` has the budget and the refused materials taken out."""
    named = [(m.start(), k) for k, p in _NAMES.items() if (m := re.search(rf"\b(?:{p})\b", text))]
    if named:
        return min(named)[1], "name", 1.0
    if not by_meaning:
        return None, "none", 0.0
    if not _meaningful(text):
        return None, "none", 0.0
    words = " ".join(w for w in re.findall(r"[a-z]+", text) if w not in _FILLER)
    keys, vectors = _anchors()
    scores = vectors @ embed([words])[0]
    # The mean of a look's two closest phrases: steadier than one lucky match
    of_look = {
        look: np.sort([s for s, key in zip(scores, keys, strict=True) if key == look])[-2:].mean() for look in looks()
    }
    best = max(of_look, key=of_look.get)
    score = round(float(of_look[best]), 2)
    return (best, "meaning", score) if score >= MIN_SIMILARITY else (None, "none", score)


# --- The reader ----------------------------------------------------------------------------------------------


def read_locally(request: str, by_meaning: bool = True) -> tuple[Brief, dict]:
    """The Brief, and how the look was found."""
    text = _normal(request)
    cheaper = bool(_CHEAPER.search(text))
    budget, rest = _budget(text)
    rest = _CHEAPER.sub(" ", rest)
    b = Brief(budget=budget, cheaper=cheaper and budget is None)
    rest, others_stay = re.subn(_REST, " ", rest)
    kept_words, refused_on = [], []
    for kind, words in _scopes(rest):
        groups = [n for _, n in _find(_GROUPS, words)]
        parts = [n for _, n in _find(_PARTS, words)]
        colours = _find(_COLOURS, words)
        if kind == "replaced":
            if parts and b.wants and b.wants[-1].part is None:
                b.wants[-1].part = parts[0]  # "slate instead of sandstone on the pillar"
            continue
        if kind == "no":
            b.avoid += groups
            refused_on = parts if groups else []
            if not groups:
                b.keep_parts += parts
            continue
        if kind == "keep" and parts and not groups and not colours:
            b.keep_parts += parts
            continue
        if kind == "only" and parts:
            b.only_parts += parts
        elif kind == "only" and groups:
            b.only_materials += groups
            continue
        wishes = _wishes(words)
        last = b.wants[-1] if b.wants else None
        adds = wishes and wishes[0].material and wishes[0].part is None
        if words.startswith("with") and adds and last and last.material is None:
            last.material = wishes[0].material  # "green walls with a textured finish"
            wishes = wishes[1:]
        if len(refused_on) == 1 and wishes and wishes[0].part is None:
            wishes[0].part = refused_on[0]  # "no paint on the pillar, use stone"
        refused_on = []
        b.wants += wishes
        kept_words.append(words)
    try:
        look, how, score = match_look(" ".join(kept_words), by_meaning)
    except ModelUnavailable:
        look, how, score = match_look(" ".join(kept_words), by_meaning=False)
    b.look = look
    if others_stay:
        b.only_parts += [w.part for w in b.wants if w.part]
    if len(set(b.only_parts)) == 1:
        for w in b.wants:
            w.part = w.part or b.only_parts[0]  # "just the railing, make it glass"
    b.avoid, b.only_parts, b.keep_parts = _unique(b.avoid), _unique(b.only_parts), _unique(b.keep_parts)
    b.only_materials, b.wants = _unique(b.only_materials), _unique(b.wants)
    return b, {"how": how, "similarity": score}


def merge(previous: Brief, new: Brief) -> Brief:
    """A follow-up such as "no tiles" changes the last brief instead of starting over."""
    wanted = {w.material for w in new.wants if w.material}
    replaced = {w.part for w in new.wants}
    kept = [p for p in previous.keep_parts if p not in replaced and p not in new.only_parts]
    return Brief(
        look=new.look or previous.look,
        budget=new.budget if new.budget is not None else (None if new.cheaper else previous.budget),
        cheaper=new.cheaper,
        wants=_unique(
            new.wants + [w for w in previous.wants if w.part not in replaced and w.material not in new.avoid]
        ),
        avoid=_unique([g for g in previous.avoid if g not in wanted] + new.avoid),
        only_materials=new.only_materials or [g for g in previous.only_materials if not wanted],
        only_parts=new.only_parts or previous.only_parts,
        keep_parts=_unique(kept + new.keep_parts),
    )
