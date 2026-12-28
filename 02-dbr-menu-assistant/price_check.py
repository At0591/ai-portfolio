"""Check that every rupee amount in a reply belongs to the dish or meal plan it is written next to.

Looking an amount up in the menu is not enough: ₹139 is a real price, but not for the half mutton
biryani. So each amount is tied to the dish named just before it (or straight after it, as in
"₹249 for Chicken Lababdar"), the size is worked out, and the two are compared with the menu.

The check is strict on purpose. If it cannot tell which dish an amount belongs to, it reports a
problem, and the model gets one chance to write the reply more clearly.

The website runs a TypeScript copy of this file. Both are tested on evals/price_cases.json.
"""

from __future__ import annotations

import re

AMOUNT = re.compile(r"(?:₹|\brs\.?|\binr)\s*(\d[\d,]*(?:\.\d+)?)|(\d[\d,]*(?:\.\d+)?)\s*(?:rupees|/-)", re.I)
PLAN_LINE = re.compile(r"(\d+)-Meal [\w ]+: veg thalis ₹([\d,.]+) \(₹([\d,.]+) a meal\) "
                       r"or chicken thalis ₹([\d,.]+) \(₹([\d,.]+) a meal\)")
PLAN = re.compile(r"\b(\d+)[- ]?meals?\b", re.I)
SIZE_AFTER = re.compile(r"^\s*(?:for|\()\s*(?:the |a )?(half|full)\b", re.I)
SIZE_BETWEEN = re.compile(r"\b(Half|Full|(?:half|full)(?= (?:plate|portion|size|one|handi)))\b")
SIZE_AFTER_NAME = re.compile(r"^ (Half|Full)\b")
SIZE_BEFORE = re.compile(r"\b(half|full)\s+$", re.I)
KG = re.compile(r"\b(?:\d+ ?)?(?:kg|kilo|kilogram)\b", re.I)
KG_AFTER = re.compile(r"^\s*(?:per|a|/|for (?:1|a|one))\s*(?:kg|kilo|kilogram)\b", re.I)
DIET = re.compile(r"\b(non-veg|veg|vegetarian|chicken)\b", re.I)
DIET_AFTER = re.compile(r"^[^.,;₹]{0,30}?(?:\b(?:for|with)|\()\s*(?:the )?(non-veg|veg|vegetarian|chicken)\b", re.I)
TOTAL_BEFORE = re.compile(r"(?:total|comes? to|altogether|in all)[^.₹]{0,30}$", re.I)
EACH_AFTER = re.compile(r"^\s*(?:each|apiece)\b", re.I)
WORD_NUMBERS = {w: n for n, w in enumerate("one two three four five six seven eight nine ten".split(), 1)}
# "so 3 come to ₹360"
COMES_TO = re.compile(r"(?<![₹\d,.\w])(\d+|" + "|".join(WORD_NUMBERS) + r")\b[^.₹\d]{0,60}?\bcomes? to\s*$", re.I)
BUDGET_BEFORE = re.compile(r"(?:under|below|within|less than|up to|budget of)\s*$", re.I)
DENIED_BEFORE = re.compile(r"(?:\bnot|n['\u2019]t)\s+(?:priced at |at |for )?$|(?:can['\u2019]t|cannot|unable to) (?:confirm|apply|offer|give|honou?r|match|accept)[^.₹]{0,25}$", re.I)
# "₹249 for Chicken Lababdar" or "the ₹139 price is for the Chicken Dum Biryani - Half"
FOR_BEFORE_DISH = re.compile(r"^\s*(?:for|(?:is|was) the price (?:of|for)|(?:price|one|rate|figure) (?:is|was|belongs to)(?: for| of)?) (?:the |our |an? |one |\d+ )?(?:half |full )?", re.I)
# A customer's own number may be repeated to put it right, never to agree with it.
QUOTED_AS_PRICE = re.compile(r"^[\s,:(-]*(?:(?:is|are|at|costs?|for|priced|only|just|still|on|direct|orders?|our)\b[\s,:(-]*)*$", re.I)
ELSEWHERE = re.compile(r"\b(?:not|zomato|swiggy|magicpin|apps?|paid|charged|saw|seen|seeing|mentioned|friend|friend['’]s|you see)\b|n['’]t\b", re.I)
AGREES = re.compile(r"\b(?:(?:can|i|we) confirm|confirmed|now|new price|offer|discount|special|honou?r|deal)\b", re.I)
JOINER = re.compile(r"^(?:\s|,|&|\band\b|\bor\b)+$")
NAME_RUN = re.compile(r"\b[A-Z][a-z]+(?: [A-Z][a-z]+)+\b")
# Capitalised words that are not part of a dish name.
NOT_DISHES = set("A An And At For From Half Full If In It Its On One Or Our The These They This Two We With You Your "
                 "Zomato Swiggy Magicpin Rasoi Mumbai Andheri West Versova Four Bungalows Lokhandwala Oshiwara Nagar "
                 "Veera Desai Yari Road Meal Starter Work Month App Prices Price Direct Monday Tuesday Wednesday "
                 "Thursday Friday Saturday Sunday".split())


def to_number(text: str) -> float:
    return float(text.replace(",", "").rstrip("."))


def rupees(amount: float) -> str:
    return f"₹{amount:g}"


def split_name(name: str) -> tuple[str, str]:
    """"Mutton Dum Biryani - Half" -> ("Mutton Dum Biryani", "half"); "(1kg)" and "(per Kg)" -> "kg"."""
    if m := re.match(r"^(.*) - (Half|Full)$", name):
        return m[1], m[2].lower()
    if m := re.match(r"^(.*) \((?:1kg|per Kg)\)$", name):
        return m[1], "kg"
    return name, ""


class PriceChecker:
    def __init__(self, items: list[dict], context: str):
        self.sizes: dict[str, dict[str, float | None]] = {}  # base name -> size -> price
        self.names: dict[str, tuple[str, str]] = {}          # any written name -> (base name, size)
        for item in items:
            base, size = split_name(item["name"])
            self.sizes.setdefault(base, {})[size] = item["price_inr"]
            self.names[item["name"].lower()] = (base, size)
        for base in self.sizes:
            self.names.setdefault(base.lower(), (base, ""))
        longest_first = sorted(self.names, key=lambda n: (-len(n), n))
        self.dish = re.compile(r"(?<!\w)(" + "|".join(map(re.escape, longest_first)) + r")s?(?!\w)", re.I)
        self.plans: dict[float, tuple[str, str]] = {}        # amount -> (meals in the plan, diet)
        for m in PLAN_LINE.finditer(context):
            for diet, total, each in (("veg", m[2], m[3]), ("chicken", m[4], m[5])):
                self.plans[to_number(total)] = self.plans[to_number(each)] = (m[1], diet)

    def _mentions(self, text: str) -> list[dict]:
        """Every dish named in the text, plus capitalised names that are not on the menu (base None)."""
        found = []
        for m in self.dish.finditer(text):
            if " " not in m[1] and not m[1][0].isupper():
                continue  # "dal, rice and chapati" describes a meal; "Chapati" names the dish
            base, size = self.names[m[1].lower()]
            if not size and "half" in self.sizes[base] and (after := SIZE_AFTER_NAME.search(text[m.end():])):
                size = after[1].lower()  # "Chicken Dum Biryani Half", without the dash
            found.append({"start": m.start(), "end": m.end(), "text": m[0], "base": base, "size": size})
        # Blank out known dishes, then look for other capitalised names in what is left.
        rest = list(text)
        for d in found:
            rest[d["start"]:d["end"]] = "." * (d["end"] - d["start"])
        for m in NAME_RUN.finditer("".join(rest)):
            words = [w for w in m[0].split(" ") if w not in NOT_DISHES]
            if len(words) >= 2:
                found.append({"start": m.start(), "end": m.end(), "text": " ".join(words), "base": None, "size": ""})
        return sorted(found, key=lambda d: d["start"])

    def _price(self, dish: dict, text: str, start: int, end: int) -> tuple[str, list[float | None]]:
        """The full dish name and the prices that would be right for it at this place in the text."""
        sizes = self.sizes[dish["base"]]
        if len(sizes) == 1:
            return dish["base"], list(sizes.values())
        between, after = text[dish["end"]:start], text[end:]
        if "half" in sizes:
            size = dish["size"]
            in_between = SIZE_BETWEEN.findall(between) if dish["end"] <= start else []
            if m := SIZE_AFTER.search(after):
                size = m[1].lower()
            elif in_between:
                size = in_between[-1].lower()
            elif not size and (m := SIZE_BEFORE.search(text[:dish["start"]])):
                size = m[1].lower()
            if not size:
                return dish["base"], []
            return f"{dish['base']} - {size.capitalize()}", [sizes[size]]
        if dish["size"] == "kg" or KG_AFTER.search(after):
            return f"{dish['base']} by the kilogram", [sizes["kg"]]
        sentence = re.split(r"[.!?]\s", text[:start])[-1]
        return dish["base"], [sizes[""]] + ([sizes["kg"]] if KG.search(sentence) else [])

    def _multiplied(self, dish: dict, price: float, amount: float, orders: dict[str, int],
                    text: str, start: int, end: int) -> bool:
        """True if the amount is this dish's price times the quantity ordered or written: "3 come to ₹360"."""
        if EACH_AFTER.search(text[end:]):
            return False
        for name, qty in orders.items():
            base, size = self.names.get(name.lower(), (None, ""))
            if base == dish["base"] and self.sizes[base].get(size) == price and price * qty == amount:
                return True
        said = COMES_TO.search(text[:start])
        if not said:
            return False
        qty = WORD_NUMBERS.get(said[1].lower()) or int(said[1])
        return price * qty == amount

    def _dish_problem(self, dish: dict, amount: float, orders: dict[str, int],
                      text: str, start: int, end: int) -> str | None:
        if dish["base"] is None:
            return f'{rupees(amount)} is written next to "{dish["text"]}", which is not an exact dish name from the menu'
        name, prices = self._price(dish, text, start, end)
        if amount in prices:
            return None
        if not prices:
            return f'{rupees(amount)} for "{name}" does not say Half or Full; give the size with the price'
        if prices[0] is None:
            return f'"{name}" has no fixed price; it is quoted on WhatsApp'
        if any(p and self._multiplied(dish, p, amount, orders, text, start, end) for p in prices):
            return None
        return f'{rupees(amount)} is written next to "{name}", but that dish is {rupees(prices[0])}'

    def _corrects_customer(self, dish: dict, amount: float, text: str, start: int, end: int) -> bool:
        """True for "it is ₹249 here, so the ₹299 you saw may be the app price": the real price is
        given too, and the customer's number is put down to an app or denied."""
        if dish["base"] is None or QUOTED_AS_PRICE.search(text[dish["end"]:start]):
            return False
        prices = self._price(dish, text, start, end)[1]
        stated = {to_number(m[1] or m[2]) for m in AMOUNT.finditer(text)}
        sentence = re.split(r"[.!?]\s", text[:start])[-1] + re.split(r"[.!?](?:\s|$)", text[end:])[0]
        return bool(stated & set(prices)) and bool(ELSEWHERE.search(sentence)) and not AGREES.search(sentence)

    def _plan_problem(self, amount: float, text: str, start: int, end: int, dishes: list[dict]) -> str | None:
        meals, diet = self.plans[amount]
        problem = f"{rupees(amount)} is the {meals}-meal plan with {diet} thalis; name that plan with the price"
        named = [m for m in PLAN.finditer(text[:start]) if m[1] in {p[0] for p in self.plans.values()}]
        if not named or named[-1][1] != meals:
            return problem
        if any(d["start"] > named[-1].start() and "Thali" not in d["text"] for d in dishes if d["end"] <= start):
            return problem
        near = DIET_AFTER.search(text[end:])
        words = [near[1]] if near else DIET.findall(text[:start])
        said = {"vegetarian": "veg", "non-veg": "chicken"}.get(words[-1].lower(), words[-1].lower()) if words else ""
        return None if said == diet else problem

    def check(self, answer: str, question: str = "", total: float | None = None,
              orders: dict[str, int] | None = None) -> list[str]:
        text = answer.replace("\u2013", "-").replace("\u2014", "-")
        asked = {to_number(n) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", question)}
        mentions = self._mentions(text)
        problems: list[str] = []
        for m in AMOUNT.finditer(text):
            amount, start, end = to_number(m[1] or m[2]), m.start(), m.end()
            if total and amount == total and TOTAL_BEFORE.search(text[:start]):
                continue
            if amount in asked and (BUDGET_BEFORE.search(text[:start]) or DENIED_BEFORE.search(text[:start])):
                continue  # repeats the customer's own number: "under ₹150" or "it is not ₹139"
            before = [d for d in mentions if d["end"] <= start]
            if amount in self.plans:
                problem = self._plan_problem(amount, text, start, end, before)
                problems += [problem] if problem else []
                continue
            lead = FOR_BEFORE_DISH.search(text[end:])
            chosen = [d for d in mentions if lead and d["start"] == end + lead.end()]
            if not chosen and before:
                chosen = [before[-1]]
                shared = EACH_AFTER.search(text[end:]) or re.search(r"\bare\b", text[before[-1]["end"]:start])
                if shared:  # "Mutton Kosha, Mutton Masala and Mutton Bhuna at ₹399 each"
                    for d in reversed(before[:-1]):
                        if not JOINER.match(text[d["end"]:chosen[0]["start"]]):
                            break
                        chosen.insert(0, d)
            if not chosen:
                chosen = [d for d in mentions if d["start"] >= end and not re.search(r"[.!?]\s", text[end:d["start"]])][:1]
            if not chosen:
                problems.append(f"{rupees(amount)} is not next to a dish name")
            if amount in asked and chosen and all(self._corrects_customer(d, amount, text, start, end) for d in chosen):
                continue
            problems += [p for d in chosen if (p := self._dish_problem(d, amount, orders or {}, text, start, end))]
        problems = list(dict.fromkeys(problems))
        if problems:
            problems[-1] += ". Write each price straight after the exact name of its own dish, and leave totals to the system"
        return problems
