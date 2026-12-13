"""
Document Question Answering System
Rule-based knowledge base + forward chaining. No NLP libraries, no RAG.
Author: Vanditha R Gowda

Usage:
    python doc_qa.py              # interactive, uses built-in Solar System document
    python doc_qa.py notes.txt    # interactive, uses your own document
"""
import re
import sys

DOC = """The Solar System

The Sun is a star. A star is a celestial body. A planet is a celestial body. A moon is a
celestial body. A dwarf planet is a celestial body. A gas giant is a planet. An ice giant is a
planet.

Mercury is a planet. Mercury orbits the Sun. Mercury is the smallest planet in the Solar
System. Mercury is the first planet from the Sun. The diameter of Mercury is 4879 km. The
orbital period of Mercury is 88 days. Mercury has no moons.

Venus is the hottest planet in the Solar System. Venus orbits the Sun. Venus is the second
planet from the Sun. Venus is also called the Morning Star. The diameter of Venus is 12104 km.
The orbital period of Venus is 225 days. Venus has no moons. Venus is made mostly of rock and
metal.

Earth is a planet. Earth orbits the Sun. Earth is the third planet from the Sun. The diameter
of Earth is 12742 km. The orbital period of Earth is 365 days. Earth has one moon. The Moon is
a natural satellite of Earth. Earth is known for liquid water on its surface.

Mars is a planet. Mars orbits the Sun. Mars is called the Red Planet. Mars is the fourth
planet from the Sun. The diameter of Mars is 6779 km. The orbital period of Mars is 687 days.
Mars has two moons. Phobos and Deimos are moons of Mars. Mars is made mostly of rock.

Jupiter is the largest planet in the Solar System. Jupiter is a gas giant. Jupiter orbits the
Sun. Jupiter is the fifth planet from the Sun. The diameter of Jupiter is 139820 km. The
orbital period of Jupiter is 4333 days. Jupiter has 95 moons. Ganymede is a moon of Jupiter.
Ganymede is the largest moon in the Solar System. Jupiter is made mostly of hydrogen and
helium. Jupiter is known for the Great Red Spot.

Saturn is a gas giant. Saturn orbits the Sun. Saturn is the sixth planet from the Sun. The
diameter of Saturn is 116460 km. The orbital period of Saturn is 10759 days. Saturn has 146
moons. Titan is a moon of Saturn. Saturn has prominent rings. Saturn is made mostly of
hydrogen and helium.

Uranus is an ice giant. Uranus orbits the Sun. Uranus is the seventh planet from the Sun. The
diameter of Uranus is 50724 km. The orbital period of Uranus is 30687 days. Uranus has 28
moons. Uranus has faint rings. Uranus was discovered in 1781.

Neptune is an ice giant. Neptune orbits the Sun. Neptune is the eighth planet from the Sun.
The diameter of Neptune is 49244 km. The orbital period of Neptune is 60190 days. Neptune has
16 moons. Triton is a moon of Neptune. Neptune was discovered in 1846.

Pluto is a dwarf planet. Pluto orbits the Sun. The diameter of Pluto is 2377 km."""

NUM = dict(no=0, zero=0, one=1, two=2, three=3, four=4, five=5,
           six=6, seven=7, eight=8, nine=9, ten=10)
ORD = ["first", "second", "third", "fourth", "fifth",
       "sixth", "seventh", "eighth", "ninth"]
IDK = ("I don't know. The knowledge base has no information to answer that.", [])


def norm(s):
    s = re.sub(r"[^\w\s]", "", s.lower()).strip()
    return re.sub(r"^(the|a|an) ", "", s)


def sing(w):
    w = norm(w)
    w = re.sub(r"ies$", "y", w)
    return re.sub(r"([^s])s$", r"\1", w)


class KB:
    def __init__(self, text):
        self.facts = {}   # (relation, subject, object) -> justification
        self.names = {}   # normalised key -> display name
        self.stated = 0
        self._extract(text)
        self._infer()

    # ---------- storage helpers ----------
    def ent(self, raw):
        k = norm(raw)
        self.names.setdefault(k, re.sub(r"^(the|a|an) ", "", raw.strip(), flags=re.I))
        return k

    def name(self, k):
        return self.names.get(k, k)

    def has(self, r, s, o):
        return (r, s, o) in self.facts

    def add(self, r, s, o, why):
        if self.has(r, s, o):
            return False
        self.facts[(r, s, o)] = why
        return True

    def subj(self, r, o):
        return sorted(s for (rr, s, oo) in self.facts if rr == r and oo == o)

    def objs(self, r, s):
        return [o for (rr, ss, o) in self.facts if rr == r and ss == s]

    def why(self, r, s, o, depth=0):
        w = self.facts.get((r, s, o))
        if w is None or depth > 4:
            return []
        if isinstance(w, str):
            return [w]
        out = [w[0]]
        for p in w[1:]:
            out += self.why(*p, depth + 1)
        return out

    # ---------- step 1: sentences -> facts ----------
    RULES = [
        (r"^(.+?) and (.+?) are moons of (.+)$",
         lambda m: [("moon_of", m[1], m[3]), ("moon_of", m[2], m[3])]),
        (r"^(.+?) is (?:a moon|a natural satellite) of (.+)$",
         lambda m: [("moon_of", m[1], m[2])]),
        (r"^(.+?) is the (largest|smallest|hottest|coldest) ([\w ]+?)(?: in the .+)?$",
         lambda m: [("is_a", m[1], m[3]),
                    ("sup", m[1], m[2].lower() + "|" + norm(m[3]))]),
        (r"^(.+?) is the (first|second|third|fourth|fifth|sixth|seventh|eighth|ninth) planet from the Sun$",
         lambda m: [("pos", m[1], ORD.index(m[2].lower()) + 1)]),
        (r"^the ([\w ]+?) of (.+?) is (?:about |approximately )?([\d,.]+)\s*(\w+)?$",
         lambda m: [("attr:" + norm(m[1]), m[2], m[3].replace(",", "") + "|" + (m[4] or ""))]),
        (r"^(.+?) is (?:also )?(?:called|known as|nicknamed) (.+)$",
         lambda m: [("alias", m[1], m[2])]),
        (r"^(.+?) has (\d+|no|one|two|three|four|five|six|seven|eight|nine|ten) moons?$",
         lambda m: [("moons", m[1], NUM[m[2].lower()] if m[2].lower() in NUM else int(m[2]))]),
        (r"^(\w+) has (?:(?:prominent|faint|thin|many) )?rings$",
         lambda m: [("feat", m[1], "rings")]),
        (r"^(.+?) (?:orbits|revolves around) (.+)$", lambda m: [("orbits", m[1], m[2])]),
        (r"^(.+?) was discovered in (\d{4})$", lambda m: [("found", m[1], m[2])]),
        (r"^(.+?) is known for (.+)$", lambda m: [("feat", m[1], m[2])]),
        (r"^(.+?) is made (?:mostly |mainly )?of (.+)$", lambda m: [("made", m[1], m[2])]),
        (r"^(.+?) is (?:a|an) ([\w ]+)$", lambda m: [("is_a", m[1], m[2])]),
    ]

    def _extract(self, text):
        sents = []
        for block in re.split(r"\n\s*\n", text):
            block = block.replace("\n", " ")
            sents += [s.strip() for s in re.split(r"(?<=[.!?])\s+", block) if s.strip()]
        for i, t in enumerate(sents, 1):
            body = re.sub(r"[.! ?]+$", "", t)
            if len(body.split()) < 3:
                continue                       # skips titles / fragments
            for pattern, handler in self.RULES:
                m = re.match(pattern, body, re.I)
                if not m:
                    continue
                for r, s, o in handler(m):
                    s = self.ent(s)
                    if r == "is_a":
                        o = sing(o)
                    elif r in ("moon_of", "orbits", "alias"):
                        o = self.ent(o)
                    elif r in ("feat", "made"):
                        o = norm(o)
                    self.add(r, s, str(o), f'Sentence {i}: "{t}"')
                break                           # first matching rule wins
        self.stated = len(self.facts)

    # ---------- step 2: forward chaining ----------
    def _infer(self):
        if "sun" in self.names:
            self.add("part_of", "sun", "solar system", ["Rule R4b"])
        changed = True
        while changed:
            changed = False
            for (r, s, o) in list(self.facts):
                p = (r, s, o)
                if r == "moon_of":
                    changed |= self.add("orbits", s, o, ["Rule R2: moon of X orbits X", p])
                    changed |= self.add("is_a", s, "moon", ["Rule R2b: moon_of implies moon", p])
                elif r == "orbits":
                    changed |= self.add("has_sat", o, s, ["Rule R3: inverse of orbits", p])
                    if o == "sun":
                        changed |= self.add("part_of", s, "solar system",
                                            ["Rule R4: orbits the Sun => part of Solar System", p])
                    if self.has("part_of", o, "solar system"):
                        changed |= self.add("part_of", s, "solar system",
                                            ["Rule R5: orbits a part of the Solar System", p,
                                             ("part_of", o, "solar system")])
                elif r == "is_a":
                    for z in self.objs("is_a", o):
                        changed |= self.add("is_a", s, z,
                                            ["Rule R1: is_a is transitive", p, ("is_a", o, z)])

    # ---------- step 3: questions ----------
    def res(self, text):
        k = norm(text)
        for (r, s, o) in self.facts:
            if r == "alias" and o == k:
                return s
        return k if k in self.names else None

    def instances(self, cls):
        classes = {o for (r, s, o) in self.facts if r == "is_a"}
        return [x for x in self.subj("is_a", cls) if x not in classes]

    def diam(self, e):
        v = self.objs("attr:diameter", e)
        return float(v[0].split("|")[0]) if v else None

    def lst(self, keys):
        return ", ".join(self.name(k) for k in keys)

    def yn(self, r, s, o, text):
        if self.has(r, s, o):
            return f"Yes. {text}.", self.why(r, s, o)
        return "No. The knowledge base does not support that.", ["Closed-world assumption"]

    def answer(self, q):
        q = q.strip().lower()
        q = re.sub(r"[?!.]+$", "", q)
        q = re.sub(r"^what's\b", "what is", q)
        q = re.sub(r"^tell me about ", "what is ", q)
        for pattern, handler in self.QUESTIONS:
            m = re.match(pattern, q)
            if m:
                return handler(self, *m.groups()) or IDK
        return IDK

    # each handler returns (answer_text, [reasons]) or None
    def q_part(self, e, c):
        e = self.res(e)
        return e and self.yn("part_of", e, norm(c), f"{self.name(e)} is part of the Solar System")

    def q_cmp(self, a, w, b):
        a, b = self.res(a), self.res(b)
        x, y = self.diam(a), self.diam(b)
        if x and y:
            ok = x < y if w == "smaller" else x > y
            return (("Yes. " if ok else "No. ") +
                    f"{self.name(a)} ({x:g} km) vs {self.name(b)} ({y:g} km)."), ["Comparison of diameters"]

    def q_orbit(self, a, b):
        a, b = self.res(a), self.res(b)
        return a and b and self.yn("orbits", a, b, f"{self.name(a)} orbits {self.name(b)}")

    def q_isa(self, e, c):
        e = self.res(e)
        return e and self.yn("is_a", e, sing(c), f"{self.name(e)} is a {sing(c)}")

    def q_which_cmp(self, w, a, b):
        a, b = self.res(a), self.res(b)
        x, y = self.diam(a), self.diam(b)
        if x and y:
            win = a if (x < y if w == "smaller" else x > y) else b
            return f"{self.name(win)} is {w}.", ["Comparison of diameters"]

    def q_moons(self, e):
        e = self.res(e)
        n = self.objs("moons", e)[0] if e and self.objs("moons", e) else None
        if n is not None:
            n = int(n)
            return f"{self.name(e)} has {n} moon{'s' if n != 1 else ''}.", self.why("moons", e, str(n))

    def q_count(self, c):
        c = sing(c)
        x = self.instances(c)
        return x and (f"There are {len(x)} {c}s: {self.lst(x)}.", ["Counted after inference"])

    def q_found(self, e):
        e = self.res(e)
        y = self.objs("found", e)[0] if e and self.objs("found", e) else None
        return y and (f"{self.name(e)} was discovered in {y}.", self.why("found", e, y))

    def q_pos(self, e):
        e = self.res(e)
        p = self.objs("pos", e)[0] if e and self.objs("pos", e) else None
        return p and (f"{self.name(e)} is the {ORD[int(p) - 1]} planet from the Sun.", self.why("pos", e, p))

    def q_attr(self, a, e):
        e = self.res(e)
        v = self.objs("attr:" + a, e)[0] if e and self.objs("attr:" + a, e) else None
        return v and (f"The {a} of {self.name(e)} is {v.replace('|', ' ')}.", self.why("attr:" + a, e, v))

    def q_nth(self, n):
        if n not in ORD:
            return None
        p = str(ORD.index(n) + 1)
        x = self.subj("pos", p)
        return x and (f"{self.name(x[0])} is the {n} planet from the Sun.", self.why("pos", x[0], p))

    def q_super(self, c, s, d):
        k = c or d
        x = self.subj("sup", f"{s}|{k}")
        return x and (f"{self.name(x[0])} is the {s} {k}.", self.why("sup", x[0], f"{s}|{k}"))

    def q_alias(self, a):
        e = self.res(a)
        return e and (f"{self.name(e)} is called {a}.", [])

    def q_known(self, c, f):
        x = [e for e in self.subj("feat", norm(f)) if self.has("is_a", e, sing(c))]
        return x and (f"{self.lst(x)}: {f}.", [w for e in x for w in self.why("feat", e, norm(f))])

    def q_made(self, e):
        e = self.res(e)
        m = self.objs("made", e)[0] if e and self.objs("made", e) else None
        return m and (f"{self.name(e)} is made mostly of {m}.", self.why("made", e, m))

    def q_moon_list(self, e):
        e = self.res(e)
        x = self.subj("moon_of", e) if e else []
        return x and ("Moons in the document: " + self.lst(x) + ".", [])

    def q_orbiters(self, c, e):
        e = self.res(e)
        x = [a for a in self.subj("orbits", e) if not c or self.has("is_a", a, sing(c))] if e else []
        return x and (f"{self.lst(x)} orbit(s) {self.name(e)}.", [])

    def q_are(self, c):
        x = self.instances(sing(c))
        return x and (f"{self.lst(x)} are {c}.", [])

    # NEW feature: extremes by number of moons / distance
    def q_most_moons(self, w):
        pairs = [(int(o), s) for (r, s, o) in self.facts if r == "moons"]
        if pairs:
            n, s = (max if w == "most" else min)(pairs)
            return f"{self.name(s)} has the {w} moons ({n}).", self.why("moons", s, str(n))

    def q_closest(self, w):
        pairs = [(int(o), s) for (r, s, o) in self.facts if r == "pos"]
        if pairs:
            n, s = (min if w == "closest" else max)(pairs)
            return f"{self.name(s)} is the {w} planet to the Sun.", self.why("pos", s, str(n))

    def q_describe(self, e):
        e = self.res(e)
        if not e:
            return None
        b = ([f"a {c}" for c in self.objs("is_a", e)] +
             [f"a moon of {self.name(p)}" for p in self.objs("moon_of", e)] +
             [f"also called {self.name(a)}" for a in self.objs("alias", e)] +
             [f"orbiting {self.name(p)}" for p in self.objs("orbits", e)])
        return b and (f"{self.name(e)} is " + "; ".join(b) + ".", [])

    QUESTIONS = [
        (r"^is (.+?) part of (.+)$", q_part),
        (r"^is (.+?) (larger|bigger|smaller) than (.+)$", q_cmp),
        (r"^does (.+?) orbit (.+)$", q_orbit),
        (r"^is (.+?) (?:a|an) (.+)$", q_isa),
        (r"^which (?:\w+ )?is (larger|bigger|smaller),? (.+?) or (.+)$", q_which_cmp),
        (r"^which (?:\w+ )?has the (most|fewest) moons$", q_most_moons),
        (r"^which (?:\w+ )?is the (closest|farthest|furthest) (?:\w+ )?(?:to|from) the sun$",
         lambda self, w: self.q_closest("farthest" if w == "furthest" else w)),
        (r"^how many moons (?:does|do) (.+?) have$", q_moons),
        (r"^how many ([\w ]+?) are there$", q_count),
        (r"^when was (.+?) discovered$", q_found),
        (r"^what is the position of (.+)$", q_pos),
        (r"^what is the ([\w ]+?) of (.+)$", q_attr),
        (r"^which planet is (?:the )?(\w+) from the sun$", q_nth),
        (r"^(?:which|what) (?:is the )?(?:(\w+) is the )?(largest|smallest|hottest) ?(\w*)", q_super),
        (r"^which \w+ is (?:called|known as) (.+)$", q_alias),
        (r"^which (\w+) (?:is known for|have) (.+)$", q_known),
        (r"^what is (.+?) made of$", q_made),
        (r"^(?:list the moons of|what are the moons of) (.+)$", q_moon_list),
        (r"^(?:which|what) (?:(\w+) )?orbits? (.+)$", q_orbiters),
        (r"^which \w+ are (.+)$", q_are),
        (r"^(?:what|who) (?:is|are) (.+)$", q_describe),
    ]


def main():
    text = DOC
    if len(sys.argv) > 1:
        with open(sys.argv[1], encoding="utf-8") as f:
            text = f.read()
    kb = KB(text)
    print("Document Question Answering System")
    print(f"Knowledge base: {kb.stated} stated facts, {len(kb.facts) - kb.stated} inferred facts.")
    print("Ask a question (type 'quit' to exit).\n")
    while True:
        try:
            q = input("Q> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if q.lower() in ("quit", "exit", "q"):
            break
        if not q:
            continue
        ans, reasons = kb.answer(q)
        print("A>", ans)
        for r in dict.fromkeys(reasons).keys():
            print("   because:", r)
        print()


if __name__ == "__main__":
    main()
