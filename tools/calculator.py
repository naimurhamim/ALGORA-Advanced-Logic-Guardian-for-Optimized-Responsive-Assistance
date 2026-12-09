# -*- coding: utf-8 -*-
"""
Algora 2.0 — Calculator & Unit Converter (Zero-LLM)
Supports Bangla & English arithmetic, percentages, and common unit conversions.
"""

import math
import re

from simpleeval import simple_eval

# ── Bangla/mixed number word → digit map ─────────────────────────
BN_NUMBERS = {
    "শূন্য": "0", "এক": "1", "দুই": "2", "তিন": "3", "চার": "4",
    "পাঁচ": "5", "ছয়": "6", "ছয়": "6", "সাত": "7", "আট": "8", "নয়": "9", "নয়": "9",
    "দশ": "10", "এগারো": "11", "বারো": "12", "তেরো": "13", "চৌদ্দ": "14",
    "পনেরো": "15", "ষোলো": "16", "সতেরো": "17", "আঠারো": "18", "উনিশ": "19",
    "বিশ": "20", "একুশ": "21", "বাইশ": "22", "তেইশ": "23", "চব্বিশ": "24",
    "পঁচিশ": "25", "ত্রিশ": "30", "পঁয়ত্রিশ": "35", "চল্লিশ": "40",
    "পঁয়তাল্লিশ": "45", "পঞ্চাশ": "50", "পঞ্চান্ন": "55", "ষাট": "60",
    "সত্তর": "70", "পঁচাত্তর": "75", "আশি": "80", "নব্বই": "90",
    "একশো": "100", "একশ": "100", "দুইশো": "200", "পাঁচশো": "500",
    "হাজার": "1000", "লাখ": "100000", "কোটি": "10000000",
}

BN_OPS = {
    "যোগ": "+", "বিয়োগ": "-", "গুণ": "*", "ভাগ": "/",
    "plus": "+", "minus": "-", "times": "*", "divided by": "/",
    "এর সাথে": "+", "থেকে বিয়োগ": "-", "দিয়ে গুণ": "*",
    "দিয়ে ভাগ": "/", "power": "**", "এর পাওয়ার": "**",
    "square": "**2", "root": "**0.5",
    "এক্স": "*", "×": "*",
    "mul": "*", "multiply": "*", "multiplied by": "*",
    "div": "/", "divide": "/",
    "add": "+", "sub": "-", "subtract": "-",
}

# Unit conversion tables (dimension-based for uniform cross-unit accuracy)
_UNIT_ALIASES = {
    "km": "km", "kilometer": "km", "kilometers": "km", "কিলোমিটার": "km", "কিমি": "km",
    "mile": "mile", "miles": "mile", "মাইল": "mile",
    "m": "m", "meter": "m", "meters": "m", "মিটার": "m",
    "ft": "ft", "foot": "ft", "feet": "ft", "ফুট": "ft",
    "yd": "yard", "yard": "yard", "yards": "yard", "গজ": "yard",
    "cm": "cm", "centimeter": "cm", "সেমি": "cm", "সেন্টিমিটার": "cm",
    "mm": "mm", "millimeter": "mm", "মিলিমিটার": "mm",
    "inch": "inch", "inches": "inch", "in": "inch", "ইঞ্চি": "inch",
    "kg": "kg", "kilogram": "kg", "kilograms": "kg", "কেজি": "kg", "কিলোগ্রাম": "kg",
    "lb": "lb", "lbs": "lb", "pound": "lb", "pounds": "lb", "পাউন্ড": "lb",
    "g": "g", "gram": "g", "grams": "g", "গ্রাম": "g",
    "mg": "mg", "milligram": "mg", "মিলিগ্রাম": "mg",
    "ton": "ton", "tons": "ton", "টন": "ton",
    "c": "c", "celsius": "c", "সেলসিয়াস": "c",
    "f": "f", "fahrenheit": "f", "ফারেনহাইট": "f",
    "k": "k", "kelvin": "k", "কেলভিন": "k",
    "kb": "kb", "kilobyte": "kb", "কেবি": "kb",
    "gb": "gb", "gigabyte": "gb", "gigabytes": "gb", "জিবি": "gb",
    "mb": "mb", "megabyte": "mb", "megabytes": "mb", "এমবি": "mb",
    "tb": "tb", "terabyte": "tb", "terabytes": "tb", "টিবি": "tb",
    "hour": "hour", "hours": "hour", "hr": "hour", "hrs": "hour", "ঘণ্টা": "hour", "ঘন্টা": "hour",
    "minute": "minute", "minutes": "minute", "min": "minute", "mins": "minute", "মিনিট": "minute",
    "second": "second", "seconds": "second", "sec": "second", "secs": "second", "সেকেন্ড": "second",
    "day": "day", "days": "day", "দিন": "day",
    "week": "week", "weeks": "week", "সপ্তাহ": "week",
    # Volume
    "l": "liter", "liter": "liter", "liters": "liter", "litre": "liter", "litres": "liter", "লিটার": "liter",
    "ml": "ml", "milliliter": "ml", "milliliters": "ml", "মিলি": "ml", "মিলিলিটার": "ml",
    "gal": "gallon", "gallon": "gallon", "gallons": "gallon", "গ্যালন": "gallon",
    # Speed
    "kmh": "kmh", "kph": "kmh", "km/h": "kmh", "কিমি/ঘণ্টা": "kmh",
    "mph": "mph", "মাইল/ঘণ্টা": "mph",
    "m/s": "ms", "mps": "ms",
    # Area & Bangladeshi land units
    "sqft": "sqft", "sq.ft": "sqft", "বর্গফুট": "sqft",
    "sqm": "sqm", "sq.m": "sqm", "বর্গমিটার": "sqm",
    "katha": "katha", "কাঠা": "katha",
    "bigha": "bigha", "বিঘা": "bigha",
    "decimal": "decimal", "shotok": "decimal", "শতক": "decimal", "ডিসিম্যাল": "decimal",
    "acre": "acre", "acres": "acre", "একর": "acre",
}

_UNIT_DIMENSIONS: dict[str, dict[str, float]] = {
    "length": {
        "mm": 0.001, "cm": 0.01, "inch": 0.0254, "ft": 0.3048,
        "yard": 0.9144, "m": 1.0, "km": 1000.0, "mile": 1609.344,
    },
    "mass": {
        "mg": 0.001, "g": 1.0, "kg": 1000.0, "lb": 453.59237, "ton": 1_000_000.0,
    },
    "data": {
        "kb": 1.0, "mb": 1024.0, "gb": 1024.0 ** 2, "tb": 1024.0 ** 3,
    },
    "time": {
        "second": 1.0, "minute": 60.0, "hour": 3600.0, "day": 86400.0, "week": 604800.0,
    },
    "volume": {
        "ml": 1.0, "liter": 1000.0, "gallon": 3785.411784,
    },
    "speed": {
        "ms": 1.0, "kmh": 1000.0 / 3600.0, "mph": 1609.344 / 3600.0,
    },
    "area": {
        "sqft": 1.0, "sqm": 10.7639104167, "decimal": 435.6,
        "katha": 720.0, "bigha": 14400.0, "acre": 43560.0,
    },
}


def _safe_factorial(n):
    iv = int(n)
    if iv < 0 or iv > 170:
        raise ValueError("Factorial range 0..170")
    return math.factorial(iv)


_SCI_FUNCTIONS = {
    "sqrt": math.sqrt,
    "sin": lambda x: round(math.sin(math.radians(x)), 10),
    "cos": lambda x: round(math.cos(math.radians(x)), 10),
    "tan": lambda x: round(math.tan(math.radians(x)), 10),
    "log": math.log10,
    "log10": math.log10,
    "ln": math.log,
    "abs": abs,
    "round": round,
    "factorial": _safe_factorial,
}
_SCI_NAMES = {"pi": math.pi, "e": math.e}


def _bn_digits_to_ascii(text: str) -> str:
    return text.translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789"))


def _try_percentage(text: str) -> str | None:
    t = _bn_digits_to_ascii(text.lower().strip())
    # Discount: "20% off 1500", "20 percent discount on 1500", "1500 এর 20% ডিসকাউন্ট/ছাড়"
    m_disc = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:%|percent|শতাংশ)\s*(?:off|discount(?:\s+on)?|ছাড়|ডিসকাউন্ট)\s*(?:on\s+|of\s+|from\s+)?(\d+(?:\.\d+)?)",
        t,
    )
    if m_disc:
        pct, base = float(m_disc.group(1)), float(m_disc.group(2))
        save = base * pct / 100.0
        final = base - save
        return f"{pct:g}% off {base:g} = {final:g} (save {save:g})"

    m_disc_bn = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:টাকার|টাকায়|টাকায়|টাকা|এর)\s*(?:উপর\s+)?(\d+(?:\.\d+)?)\s*(?:%|percent|শতাংশ)\s*(?:ডিসকাউন্ট|ছাড়|discount|off)",
        t,
    )
    if m_disc_bn:
        base, pct = float(m_disc_bn.group(1)), float(m_disc_bn.group(2))
        save = base * pct / 100.0
        final = base - save
        return f"{base:g} এর {pct:g}% ছাড় = {final:g} (সাশ্রয় {save:g})"

    # English: "20% of 500" or "20 percent of 500"
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|percent|শতাংশ)\s*(?:of|এর)\s*(\d+(?:\.\d+)?)", t)
    if m:
        pct, base = float(m.group(1)), float(m.group(2))
        res = base * pct / 100.0
        if res == int(res):
            res = int(res)
        return f"{pct:g}% of {base:g} = {res}"
    # Bangla: "500 এর 20%" or "500 এর 20 শতাংশ"
    m2 = re.search(r"(\d+(?:\.\d+)?)\s*এর\s*(\d+(?:\.\d+)?)\s*(?:%|percent|শতাংশ)", t)
    if m2:
        base, pct = float(m2.group(1)), float(m2.group(2))
        res = base * pct / 100.0
        if res == int(res):
            res = int(res)
        return f"{base:g} এর {pct:g}% = {res}"
    return None


def _try_bill_split(text: str) -> str | None:
    t = _bn_digits_to_ascii(text.lower().strip())
    m = re.search(
        r"(?:split|divide)\s+(\d+(?:\.\d+)?)\s+(?:between|among|by|into)\s+(\d+(?:\.\d+)?)",
        t,
    )
    if not m:
        m = re.search(
            r"(\d+(?:\.\d+)?)\s*(?:টাকা|বিল)?\s*(\d+(?:\.\d+)?)\s*(?:জনে|জনের\s*মধ্যে|ভাগে)\s*(?:ভাগ\s*করো|ভাগ|স্প্লিট)",
            t,
        )
    if not m:
        return None
    total, people = float(m.group(1)), float(m.group(2))
    if people <= 0:
        return "People count must be greater than zero."
    each = total / people
    each_val = int(each) if each == int(each) else round(each, 2)
    return f"{total:g} / {people:g} = {each_val} per person"


def _try_compound_height(text: str) -> str | None:
    t = _bn_digits_to_ascii(text.lower().strip())
    m = re.search(
        r"(\d+)\s*(?:ft|feet|foot|ফুট|')\s*(\d+(?:\.\d+)?)\s*(?:in|inch|inches|ইঞ্চি|\")?\s*(?:to|in|into|থেকে|সমান|কত)\s*([^\d\s?]+)",
        t,
    )
    if not m:
        return None
    ft = int(m.group(1))
    inch = float(m.group(2))
    target_unit = _UNIT_ALIASES.get(m.group(3).strip(".,?"))
    meters = (ft * 12.0 + inch) * 0.0254
    if target_unit == "cm":
        return f"{ft} ft {inch:g} in = {meters * 100.0:.2f} cm"
    if target_unit == "m":
        return f"{ft} ft {inch:g} in = {meters:.3f} m"
    if target_unit == "inch":
        return f"{ft} ft {inch:g} in = {ft * 12.0 + inch:g} inch"
    return None


def _try_unit_conversion(text: str) -> str | None:
    comp = _try_compound_height(text)
    if comp:
        return comp

    t = _bn_digits_to_ascii(text.lower().strip())
    # Replace Bangla number words if any before unit matching
    for word, digit in sorted(BN_NUMBERS.items(), key=lambda x: len(x[0]), reverse=True):
        t = t.replace(word, digit)

    m = re.search(
        r"(-?\d+(?:\.\d+)?)\s*([^\d\s]+)\s+(?:to|in|into|থেকে|সমান কত|কত)\s+([^\d\s?]+)",
        t,
    )
    if not m:
        return None
    val = float(m.group(1))
    u1_raw = m.group(2).strip(".,?")
    u2_raw = m.group(3).strip(".,?")
    u1 = _UNIT_ALIASES.get(u1_raw)
    u2 = _UNIT_ALIASES.get(u2_raw)
    if not u1 or not u2 or u1 == u2:
        return None

    # Temperature conversions (affine)
    if u1 in ("c", "f", "k") and u2 in ("c", "f", "k"):
        c_val = val if u1 == "c" else ((val - 32.0) * 5.0 / 9.0 if u1 == "f" else val - 273.15)
        if u2 == "c":
            return f"{val:g}{u1.upper()} = {c_val:.2f}°C"
        if u2 == "f":
            return f"{val:g}{u1.upper()} = {(c_val * 9.0 / 5.0) + 32.0:.2f}°F"
        return f"{val:g}{u1.upper()} = {c_val + 273.15:.2f} K"

    for dim_table in _UNIT_DIMENSIONS.values():
        if u1 in dim_table and u2 in dim_table:
            out = val * dim_table[u1] / dim_table[u2]
            if abs(out - round(out)) < 1e-6:
                return f"{val:g} {u1} = {int(round(out))} {u2}"
            return f"{val:g} {u1} = {out:.4g} {u2}"

    return None


def _normalize_expression(text: str) -> str:
    """Bangla/mixed text → math expression string."""
    t = _bn_digits_to_ascii(text.lower().strip())

    # Handle multiplier words like "২ শত" / "৫ হাজার" cleanly
    for word, digit in sorted(BN_NUMBERS.items(), key=lambda x: len(x[0]), reverse=True):
        if len(word) <= 3 and word.isascii():
            t = re.sub(rf"\b{re.escape(word)}\b", digit, t)
        else:
            t = t.replace(word, digit)

    for word, op in sorted(BN_OPS.items(), key=lambda x: len(x[0]), reverse=True):
        if word.isascii() and word.isalpha():
            t = re.sub(rf"\b{re.escape(word)}\b", f" {op} ", t)
        else:
            t = t.replace(word, f" {op} ")

    t = re.sub(r"(?<!\w)x(?!\w)", "*", t)
    t = t.replace("×", "*")

    # Remove non-math characters
    t = re.sub(r"[^\d\s\+\-\*\/\.\(\)\^%]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    t = t.replace("^", "**")
    return t


def _prepare_scientific_expr(text: str) -> str | None:
    """Detect & normalize scientific phrases/functions ('square root of 144', 'sin 30', '5!')."""
    t = _bn_digits_to_ascii((text or "").lower().strip())
    if not any(
        kw in t
        for kw in ("sqrt", "square root", "বর্গমূল", "factorial", "sin", "cos", "tan", "log", "ln", "abs", "pi", "!")
    ):
        return None

    for word, digit in sorted(BN_NUMBERS.items(), key=lambda x: len(x[0]), reverse=True):
        if len(word) <= 3 and word.isascii():
            t = re.sub(rf"\b{re.escape(word)}\b", digit, t)
        else:
            t = t.replace(word, digit)

    t = re.sub(r"(\d+)\s*এর\s*বর্গমূল", r"sqrt(\1)", t)
    t = re.sub(r"(?:square\s+root\s+(?:of\s+)?|বর্গমূল\s+)(-?\d+(?:\.\d+)?)", r"sqrt(\1)", t)
    t = re.sub(r"(?:factorial\s+(?:of\s+)?)(\d+)", r"factorial(\1)", t)
    t = re.sub(r"(\d+)\s*!", r"factorial(\1)", t)
    t = re.sub(r"\b(sqrt|sin|cos|tan|log10|log|ln|abs|factorial)\s+(-?\d+(?:\.\d+)?)", r"\1(\2)", t)
    t = re.sub(r"[^\da-zA-Z_\s\+\-\*\/\.\(\)\^]", " ", t)
    t = re.sub(r"\s+", " ", t).strip().replace("^", "**")
    return t or None


def calculate(expression: str) -> str:
    """Evaluate Bangla/English math expression, percentages, discounts, bill splits, scientific ops, or unit conversions."""
    if not expression:
        return "কী হিসাব করব বলুন।"

    pct_res = _try_percentage(expression)
    if pct_res:
        return pct_res

    split_res = _try_bill_split(expression)
    if split_res:
        return split_res

    conv_res = _try_unit_conversion(expression)
    if conv_res:
        return conv_res

    sci_expr = _prepare_scientific_expr(expression)
    if sci_expr:
        try:
            result = simple_eval(sci_expr, functions=_SCI_FUNCTIONS, names=_SCI_NAMES)
            if isinstance(result, float):
                result = int(result) if result == int(result) else round(result, 6)
            return f"{sci_expr} = {result}"
        except Exception:
            pass

    expr_clean = _bn_digits_to_ascii(expression)
    expr = _normalize_expression(expr_clean)

    if not expr or not any(c.isdigit() for c in expr):
        return f"হিসাবটা বুঝতে পারিনি: '{expression}'"

    try:
        result = simple_eval(expr, functions=_SCI_FUNCTIONS, names=_SCI_NAMES)
        if isinstance(result, float):
            if result == int(result):
                result = int(result)
            else:
                result = round(result, 6)
        return f"{expr} = {result}"
    except Exception:
        return "হিসাব করতে পারিনি। একটু অন্যভাবে বলুন।"
