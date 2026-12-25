#!/usr/bin/env python3
"""Build the topic-wise view of the weekly PDFs, and data/topics.json.

    python3 scripts/build-topics.py [WEEK ...]   build everything (the index is only written for all weeks)
    python3 scripts/build-topics.py --check      only check that every question has its topic

Input   output/pdf/Business_Analytics_week_N_QP.pdf   the question collection as it is published (never changed here)
        wN.final.tex, template.tex      the LaTeX that these PDFs are made from: not in this repository, because its
                                        pictures are as large as the PDFs. BA_SOURCE names its folder.
        source/topics.json              topic list, and one verified topic for every question
Output  output/pdf/topics/              the "tails", see below
        data/topics.json                the question index that the topic filter and the analysis page read

Nearly all of a weekly PDF is pictures of tables and figures. A second PDF in topic order would double the size of the site, so
the topic-wise PDF is stored without them: it is the published weekly PDF, byte for byte, followed by a small tail
with the pages in topic order. These pages use the pictures of the weekly PDF where they are.

    topic-wise PDF of a week   = weekly PDF + Business_Analytics_week_N_topics.tail
    PDF of one topic           = the "ranges" of the weekly PDF that its pictures are in + week-N/<topic>.tail

The reader puts them together. Every question is matched by a fingerprint of its text. The build stops when a
question has no topic, when an entry no longer matches a question, or when a question, an answer or a picture is
missing from a new PDF.

Many questions share a passage: a text with tables or figures. Every one of them has a topic of its own. Under a
topic the passage is printed once and complete, directly above those of its questions that belong to the topic; when
they are not all of its questions, the line above it says which ones they are. A question that asks about "the
previous question" of another topic names it in "needs": that question is shown again above it, but counted only
under its own topic.
A question about "the application in the previous question" names that question in "after": the build stops unless
it stands directly below it.

The topics of a week stand in the order in which they are best learned: "learningOrder" in source/topics.json
gives a topic its place 1, 2, 3, … in every week that has questions on it, with what it builds on before it.
"""
import hashlib, io, json, os, re, shutil, subprocess, sys, tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

WEEKS = range(1, 13)
ROOT = Path(__file__).resolve().parent.parent
SOURCE = Path(os.environ.get("BA_SOURCE", ROOT.parent / ".ba-audit")).resolve()
PDF = ROOT / "output" / "pdf"
TAILS = PDF / "topics"
REGISTRY = ROOT / "source" / "topics.json"
INDEX = ROOT / "data" / "topics.json"
QUESTION = re.compile(r"\\examheading\{([^{}]*)\}|\\begin\{qblock\}\s*\\qhead\{(\d+)\}\{([^;}]*);|\\comphead\{([^}]*)\}")
PICTURE = re.compile(r"\\(?:block|centred|opt|inline)img\{[^}]*\}\{([^}]*)\}")
HEAD = r"(?:^| )(\d+)\. \[Source Q"
JOIN = 4096             # pictures this close together in the weekly PDF are fetched in one piece


def group_end(tex, at):
    """Index after the brace group that opens at tex[at]."""
    depth = 0
    for i in range(at, len(tex)):
        depth += (tex[i] == "{") - (tex[i] == "}")
        if not depth:
            return i + 1
    sys.exit("a brace is not closed")


def fingerprint(tex):
    return hashlib.sha256(re.sub(r"\s+", " ", tex).encode()).hexdigest()[:12]


def read_week(week):
    """The questions of a week in their order, each with its exam and its complete LaTeX."""
    tex = (SOURCE / "rebuild" / f"w{week}.final.tex").read_text()
    questions, passages, exam, passage = [], [], None, None
    for m in QUESTION.finditer(tex):
        if m[1]:
            exam = m[1]
            continue
        if m[4]:                                     # the text and tables that the next questions share
            text = tex[m.start():tex.index("\\begin{qblock}", m.start())]
            numbers = [int(n) for n in re.findall(r"\d+", m[4])]
            passage = {"tex": text, "first": numbers[0], "last": numbers[-1], "exam": exam, "fingerprint": fingerprint(text)}
            passages.append(passage)
            continue
        answer = re.compile(r"\\srcans(note)?(?=\{)").search(tex, m.start())
        end = group_end(tex, answer.end())
        if answer[1]:                                # the remark that is printed under this answer
            end = group_end(tex, end)
        end += len(re.match(r"(?:\s*\\end\{qblock\})?", tex[end:])[0])
        inside = passage if passage and passage["first"] <= int(m[2]) <= passage["last"] else None
        questions.append({"week": week, "number": int(m[2]), "exam": exam, "tex": tex[m.start():end], "passage": inside})
    left = tex
    for p in passages:
        if [q["number"] for q in questions if q["passage"] is p and q["exam"] == p["exam"]] != list(range(p["first"], p["last"] + 1)):
            sys.exit(f"week {week}: the passage for {p['first']}-{p['last']} does not have its questions")
        left = left.replace(p["tex"], "", 1)
    for q in questions:
        if len(re.findall(r"\\srcans", q["tex"])) != 1 or q["tex"].count("\\qhead") != 1:
            sys.exit(f"week {week}, question {q['number']}: not exactly one answer")
        q["fingerprint"] = fingerprint(q["tex"])
        left = left.replace(q["tex"], "", 1)
    left = re.sub(r"\\examheading\{[^{}]*\}|\\(?:newpage|clearpage|par)\b|\\vspace\*?\{[^}]*\}|(?<!\\)%.*|\s", "", left)
    if left:
        sys.exit(f"week {week}: text that belongs to no question: {left[:200]!r}")
    if [q["number"] for q in questions] != list(range(1, len(questions) + 1)):
        sys.exit(f"week {week}: the question numbers are not 1, 2, 3, …")
    return questions


def classify(weeks):
    """Give every question the id and topics stored for it in source/topics.json."""
    registry = json.loads(REGISTRY.read_text())
    names = {t["id"]: t["name"] for t in registry["topics"]}
    problems = []
    if len(names) != len(registry["topics"]) or len(set(names.values())) != len(names):
        problems.append("two topics share an id or a name")
    stored = {}
    for entry in registry["questions"]:
        key = (entry["week"], entry["exam"], entry["fingerprint"])
        if key in stored:
            problems.append(f"stored twice: {entry['id']}")
        stored[key] = entry
        for topic in [entry["topic"], *entry["also"]]:
            if topic not in names:
                problems.append(f"{entry['id']}: unknown topic {topic!r}")
        if entry["topic"] in entry["also"] or len(set(entry["also"])) != len(entry["also"]):
            problems.append(f"{entry['id']}: a topic is listed twice")
    if len({e["id"] for e in stored.values()}) != len(stored):
        problems.append("two questions share an id")
    for questions in weeks.values():
        for q in questions:
            entry = stored.pop((q["week"], q["exam"], q["fingerprint"]), None)
            if entry:
                q.update(id=entry["id"], topic=entry["topic"], also=entry["also"], after=entry.get("after"), needs=entry.get("needs"))
                if entry.get("passage") != (q["passage"] and q["passage"]["fingerprint"]):
                    problems.append(f"{entry['id']}: its passage is not the one that is stored")
            else:
                problems.append(f"no topic yet: week {q['week']}, question {q['number']} ({q['exam']}), fingerprint {q['fingerprint']}")
    problems += [f"no longer in the collection: {e['id']}" for e in stored.values()]
    if problems:
        sys.exit("\n".join(problems))
    for questions in weeks.values():
        for q in questions:                          # a question about "the application in the previous question"
            above = [p["id"] for p in questions if p["topic"] == q["topic"] and p["number"] < q["number"]][-1:]
            if q["after"] and above != [q["after"]]:
                sys.exit(f"{q['id']} needs {q['after']} directly above it, in the same topic")
            if q["needs"]:                           # a question about "the test in the previous question", of another topic
                q["needs"] = next(p for p in questions if p["id"] == q["needs"])
                if q["needs"]["topic"] == q["topic"] or q["needs"]["passage"] is not q["passage"]:
                    sys.exit(f"{q['id']}: {q['needs']['id']} is not another question of its passage in another topic")
    for week, questions in weeks.items():
        found = {q["topic"] for q in questions}
        order = {t["id"]: t["learningOrder"][str(week)] for t in registry["topics"] if str(week) in t["learningOrder"]}
        if set(order) != found:
            sys.exit(f"week {week}: learningOrder is missing or not needed for {sorted(set(order) ^ found)}")
        if sorted(order.values()) != list(range(1, len(order) + 1)):
            sys.exit(f"week {week}: learningOrder is not 1, 2, 3, …: {order}")
    if {q["topic"] for questions in weeks.values() for q in questions} != set(names):
        sys.exit("there are topics without a question")
    return registry["topics"], names


def printed(name):
    """A topic name as LaTeX prints it."""
    return re.sub(r"([_&%#$])", r"\\\1", name)


def printed_items(questions):
    """What is printed under a topic, in order: a passage, then its questions, each below a question it needs."""
    items, passage = [], None
    for q in questions:
        if q["passage"] and q["passage"] is not passage:
            items.append(("passage", q["passage"], None))
        passage = q["passage"]
        if q["needs"]:
            items.append(("needed", q["needs"], q))
        items.append(("question", q, None))
    return items


def number_list(numbers, passage):
    """“Questions 2 and 3 of 2–6”, or nothing when all questions of the passage are here."""
    if len(numbers) == passage["last"] - passage["first"] + 1:
        return ""
    words = str(numbers[0]) if len(numbers) == 1 else ", ".join(map(str, numbers[:-1])) + f" and {numbers[-1]}"
    return f" \\textperiodcentered{{}} Question{'s' if len(numbers) > 1 else ''} {words} of {passage['first']}--{passage['last']}"


def topic_tex(week, groups, names):
    preamble = (SOURCE / "template.tex").read_text().split("\\begin{document}")[0]
    out = [preamble, f"\\hypersetup{{pdftitle={{Week {week} BA Questions by Topic}}}}\n"
           "% the grey line stays with its question: inside the question's own block\n"
           "\\newcommand{\\origin}{}\\newcommand{\\plainhead}{}\\let\\plainhead\\qhead\n"
           "\\renewcommand{\\qhead}[2]{\\par\\noindent{\\small\\textsf{\\textcolor{black!60}{\\origin}}}\\par\\nopagebreak\\vspace{-2pt}\\plainhead{#1}{#2}}\n"
           "% a passage stays with the first question below it when both fit on one page\n"
           "\\makeatletter\\newcommand{\\passage}[2]{\\par\\setbox0\\vbox{#1}\\setbox2\\vbox{#2}\\dimen@=\\dimexpr\\ht0+\\dp0+\\ht2+\\dp2+14pt\\relax"
           "\\ifdim\\dimen@<0.97\\textheight\\hardneed{\\dimen@}\\else\\hardneed{0.3\\textheight}\\fi\\setbox2\\box\\voidb@x #1\\nopagebreak\\vspace{6pt}\\nopagebreak}\\makeatother\n"
           "% the first question below a topic's heading starts there, on a slightly longer page or going on on the next one\n"
           "\\makeatletter\\newif\\iftopichead\\let\\plainneed\\hardneed\\renewcommand{\\hardneed}[1]{\\iftopichead\\global\\topicheadfalse\\else\\plainneed{#1}\\fi}\n"
           "\\renewenvironment{qblock}{\\par\\setbox0\\vbox\\bgroup}{\\par\\egroup\\dimen@=\\dimexpr\\ht0+\\dp0\\relax"
           "\\iftopichead\\ifdim\\dimen@>\\dimexpr\\pagegoal-\\pagetotal\\relax\\dimen@ii=\\dimexpr\\dimen@-\\pagegoal+\\pagetotal+1pt\\relax\\ifdim\\dimen@ii<40pt\\enlargethispage{\\dimen@ii}\\else\\dimen@=\\textheight\\fi\\fi\\fi"
           "\\ifdim\\dimen@<0.97\\textheight\\hardneed{\\dimen@}\\box0\\else\\hardneed{0.5\\textheight}\\unvbox0\\fi\\par}\\makeatother\n"
           "\\begin{document}\n"]
    for i, (topic, questions) in enumerate(groups):
        n = len(questions)
        out.append(("\\newpage\n" if i else "")
                   + f"\\noindent{{\\Large\\sffamily\\bfseries {printed(names[topic])}}}\\label{{topic:{topic}}}\\par\\nobreak\n"
                   + f"\\noindent{{\\small\\textsf{{\\textcolor{{black!60}}{{Week {week} \\textperiodcentered{{}} {n} question{'s' if n > 1 else ''}}}}}}}\\par\\nobreak\\vspace{{12pt}}\\topicheadtrue\n")
        items = printed_items(questions)
        for at, (kind, q, other) in enumerate(items):
            if kind == "passage":
                own = [p["number"] for p in questions if p["passage"] is q]
                text = f"\\noindent{{\\small\\textsf{{\\textcolor{{black!60}}{{{q['exam']}{number_list(own, q)}}}}}}}\\par\\nopagebreak\\vspace{{-2pt}}{q['tex']}"
                out.append(f"\\passage{{{text}}}{{\\renewcommand{{\\origin}}{{x}}{items[at + 1][1]['tex']}}}\n")
                continue
            if kind == "needed":
                out.append(f"\\renewcommand{{\\origin}}{{{q['exam']} \\textperiodcentered{{}} Shown for question {other['number']}, counted under {printed(names[q['topic']])}}}%\n{q['tex']}\n\\vspace{{10pt}}\n")
                continue
            line = q["exam"] + (" \\textperiodcentered{} Also: " + "; ".join(printed(names[t]) for t in q["also"]) if q["also"] else "")
            out.append(f"\\renewcommand{{\\origin}}{{{line}}}%\n{q['tex']}\n\\vspace{{10pt}}\n")
    return "\n".join(out) + "\n\\end{document}\n"


def typeset(week, groups, names):
    """The topic-wise PDF as LaTeX makes it, with its own copy of every picture, and the first page of every topic."""
    # the same date and folder in every build, so that an unchanged week gives an unchanged file:
    # the reader keeps what people write under the signature of the file
    env = {**os.environ, "SOURCE_DATE_EPOCH": "1767225600", "FORCE_SOURCE_DATE": "1"}
    name = f"Business_Analytics_week_{week}_topics"
    tmp = Path(tempfile.gettempdir()) / f"build-{name}"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    try:
        (tmp / f"{name}.tex").write_text(topic_tex(week, groups, names))
        for quick in (["-no-pdf"], []):
            run = subprocess.run(["xelatex", *quick, "-interaction=nonstopmode", "-halt-on-error", f"-output-directory={tmp}", str(tmp / f"{name}.tex")],
                                 cwd=SOURCE / "rebuild", env=env, capture_output=True, text=True, errors="replace")
            if run.returncode:
                sys.exit(f"week {week}: xelatex failed\n{run.stdout[-1500:]}")
        starts = {m[1]: int(m[2]) for m in re.finditer(r"\\newlabel\{topic:([^}]*)\}\{\{[^}]*\}\{(\d+)\}", (tmp / f"{name}.aux").read_text())}
        return (tmp / f"{name}.pdf").read_bytes(), starts
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


class Graft:
    """Writes pages of the typeset PDF as a tail for the weekly PDF, with the pictures taken from the weekly PDF."""

    def __init__(self, weekly, typeset):
        from pypdf import PdfReader
        self.weekly, self.new = weekly, PdfReader(io.BytesIO(typeset))
        old = PdfReader(io.BytesIO(weekly))
        self.pictures, self.free = {}, 1 + max(max(n) for n in [*old.xref.values(), old.xref_objStm] if n)
        for number, start in old.xref[0].items():
            obj = old.get_object(number)
            if number and self.is_picture(obj):
                if not re.match(rb"%d 0 obj\b" % number, weekly[start:start + 20]):
                    sys.exit(f"object {number} is not at {start}")
                body = weekly.index(b"stream", start) + 6
                end = weekly.index(b"endobj", body + len(obj._data)) + 6
                self.pictures.setdefault(self.key(obj), (number, start, end))
        self.numbers, self.places = {}, {}           # objects of the typeset PDF -> numbers in the new one, pictures

    @staticmethod
    def is_picture(obj):
        return hasattr(obj, "get") and obj.get("/Subtype") == "/Image"

    @staticmethod
    def key(obj):
        rest = sorted((k, str(v)) for k, v in obj.items() if k != "/Length")
        if any("IndirectObject" in v for _, v in rest):
            sys.exit(f"a picture that needs another object: {rest}")
        return hashlib.sha256(repr(rest).encode() + obj._data).digest()

    def write(self, value, todo):
        """A value as PDF source; objects that it points to are added to todo."""
        from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject, StreamObject
        if isinstance(value, IndirectObject):
            return b"%d 0 R" % self.number(value, todo)
        if isinstance(value, StreamObject):
            data = value._data if isinstance(value._data, bytes) else value._data.encode("latin-1")
            items = b"".join(b"%s %s" % (k.encode(), self.write(v, todo)) for k, v in dict.items(value) if k != "/Length")
            return b"<<%s/Length %d>>\nstream\n%s\nendstream" % (items, len(data), data)
        if isinstance(value, DictionaryObject):
            return b"<<" + b"".join(b"%s %s" % (k.encode(), self.write(v, todo)) for k, v in dict.items(value)) + b">>"
        if isinstance(value, ArrayObject):
            return b"[" + b" ".join(self.write(v, todo) for v in list.__iter__(value)) + b"]"
        out = io.BytesIO()
        value.write_to_stream(out)
        return out.getvalue()

    def number(self, ref, todo):
        if ref.idnum not in self.numbers:
            obj = self.new.get_object(ref)
            if self.is_picture(obj):
                found = self.pictures.get(self.key(obj))
                if not found:
                    sys.exit(f"a picture of the topic-wise PDF is not in the weekly PDF (object {ref.idnum})")
                self.numbers[ref.idnum] = found[0]
                self.places[found[0]] = found[1:]
            else:
                self.numbers[ref.idnum] = self.free
                self.free += 1
        number = self.numbers[ref.idnum]
        if number not in self.places:
            todo.append((number, ref))
        return number

    def tail(self, first, last, title, whole):
        """(tail, ranges): the pages first..last as a PDF that begins with these ranges of the weekly PDF."""
        from pypdf.generic import NameObject, TextStringObject
        done, parts, todo, used = set(), [], [], set()
        catalog, tree, info = self.free + 10**5, self.free + 10**5 + 1, self.free + 10**5 + 2
        pages = [self.new.pages[n - 1] for n in range(first, last + 1)]
        kids = [self.number(p.indirect_reference, todo) for p in pages]
        base = dict(zip((n for n, _ in todo), pages))
        while todo:
            number, ref = todo.pop(0)
            if number in done:
                continue
            done.add(number)
            obj = base.get(number) or self.new.get_object(ref)
            if number in base:                       # what a page gets from its parent, and the new parent
                source = b"/Type /Page/Parent %d 0 R" % tree
                for k in ("/MediaBox", "/Resources", "/Contents", "/Annots", "/Rotate"):
                    node, value = obj, None
                    while node is not None and value is None:
                        value = node.raw_get(k) if k in node else None
                        node = node["/Parent"].get_object() if "/Parent" in node and k not in ("/Contents", "/Annots") else None
                    if value is not None:
                        source += k.encode() + b" " + self.write(value, todo)
                source = b"<<" + source + b">>"
            else:
                source = self.write(obj, todo)
            parts.append((number, source))
        used = {int(n) for _, source in parts for n in re.findall(rb"(?<![\d.])(\d+) 0 R\b", source.split(b"stream\n", 1)[0])} & set(self.places)
        meta = {**(self.new.metadata or {}), "/Title": TextStringObject(title)}
        parts += [(catalog, b"<</Type /Catalog/Pages %d 0 R>>" % tree),
                  (tree, b"<</Type /Pages/Count %d/Kids [%s]>>" % (len(kids), b" ".join(b"%d 0 R" % k for k in kids))),
                  (info, b"<<" + b"".join(b"%s %s" % (k.encode(), self.write(v, [])) for k, v in meta.items()) + b">>")]
        # where the pictures are once the ranges are joined
        ranges = [[0, len(self.weekly)]] if whole else [[0, self.weekly.index(b"obj")]]
        if not whole:
            ranges[0][1] = self.weekly.rindex(b"\n", 0, ranges[0][1]) + 1
            for start, end in sorted(self.places[n] for n in used):
                if start - ranges[-1][1] <= JOIN:
                    ranges[-1][1] = max(ranges[-1][1], end)
                else:
                    ranges.append([start, end])
        offsets, at = {}, 0
        for a, b in ranges:
            offsets.update({n: at + self.places[n][0] - a for n in used if a <= self.places[n][0] < b})
            at += b - a
        out = bytearray(b"\n")
        for number, source in parts:
            offsets[number] = at + len(out)
            out += b"%d 0 obj\n%s\nendobj\n" % (number, source)
        xref = at + len(out)
        out += b"xref\n0 1\n0000000000 65535 f \n"
        numbers = sorted(offsets)
        runs = [i for i, n in enumerate(numbers) if not i or numbers[i - 1] != n - 1]
        for i, j in zip(runs, [*runs[1:], len(numbers)]):
            out += b"%d %d\n" % (numbers[i], j - i) + b"".join(b"%010d 00000 n \n" % offsets[n] for n in numbers[i:j])
        sign = hashlib.sha256(bytes(out)).hexdigest()[:32].encode()
        out += b"trailer\n<</Size %d/Root %d 0 R/Info %d 0 R/ID [<%s><%s>]>>\nstartxref\n%d\n%%%%EOF\n" % (info + 1, catalog, info, sign, sign, xref)
        return bytes(out), ranges


def check(pdf, questions, what):
    """The new PDF is complete: every question, every answer and every picture of these questions."""
    from pypdf import PdfReader
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(pdf)
        f.flush()
        run = subprocess.run(["pdftotext", f.name, "-"], capture_output=True, text=True, check=True)
        listed = subprocess.run(["pdfimages", "-list", f.name], capture_output=True, text=True, check=True).stdout.splitlines()[2:]
    if run.stderr.strip():
        sys.exit(f"{what}: {run.stderr[:300]}")
    text = re.sub(r"\s+", " ", run.stdout)
    items = printed_items(questions)
    asked = [q["number"] for kind, q, _ in items if kind != "passage"]
    if text.count("[Source ans:") != len(asked):
        sys.exit(f"{what}: {text.count('[Source ans:')} answers in the PDF, {len(asked)} questions")
    heads = [int(n) for n in re.findall(HEAD, text)]
    if heads != asked:
        sys.exit(f"{what}: the PDF has the questions {heads}")
    order = [m[1] or f"passage {m[2]}" for m in re.finditer(HEAD + r"|Comprehension for questions? (\d+)", text)]
    if order != [f"passage {q['first']}" if kind == "passage" else str(q["number"]) for kind, q, _ in items]:
        sys.exit(f"{what}: a question does not stand below its passage")
    pictures = sum(len(PICTURE.findall(q["tex"])) for _, q, _ in items)
    if len(listed) != pictures:
        sys.exit(f"{what}: {len(listed)} pictures in the PDF, {pictures} in the source")
    return len(PdfReader(io.BytesIO(pdf)).pages)


def build_week(week, questions, topics, names):
    order = {t["id"]: t["learningOrder"][str(week)] for t in topics if str(week) in t["learningOrder"]}
    groups = [(topic, [q for q in questions if q["topic"] == topic]) for topic in sorted(order, key=order.get)]
    weekly_path = PDF / f"Business_Analytics_week_{week}_QP.pdf"
    weekly = weekly_path.read_bytes()
    typeset_pdf, starts = typeset(week, groups, names)
    graft = Graft(weekly, typeset_pdf)
    count = len(graft.new.pages)
    folder = TAILS / f"week-{week}"
    folder.mkdir(parents=True, exist_ok=True)

    def save(path, first, last, title, qs, whole=False):
        tail, ranges = graft.tail(first, last, title, whole)
        pdf = b"".join(weekly[a:b] for a, b in ranges) + tail
        if check(pdf, qs, f"week {week}, {title}") != last - first + 1:
            sys.exit(f"week {week}, {title}: pages are missing")
        path.write_bytes(tail)
        return {"tail": str(path.relative_to(ROOT)), "version": hashlib.sha256(tail).hexdigest()[:12], "size": len(pdf)}, ranges

    title = f"Week {week} BA Questions by Topic"
    entry, _ = save(TAILS / f"Business_Analytics_week_{week}_topics.tail", 1, count, title, [q for _, qs in groups for q in qs], True)
    entry = {"week": week, "pdf": str(weekly_path.relative_to(ROOT)), "pdfVersion": hashlib.sha256(weekly).hexdigest()[:12], "pdfSize": len(weekly), **entry, "topics": []}
    for i, (topic, qs) in enumerate(groups):
        first, last = starts[topic], starts[groups[i + 1][0]] - 1 if i + 1 < len(groups) else count
        made, ranges = save(folder / f"{topic}.tail", first, last, f"{title}: {names[topic]}", qs)
        entry["topics"].append({"id": topic, "learningOrder": order[topic], "pages": [first, last], **made, "ranges": ranges})
    for old in folder.glob("*.tail"):
        if old.stem not in starts:
            old.unlink()
    print(f"week {week:2}: {len(questions)} questions, {len(groups)} topics, {count} pages, weekly PDF {len(weekly) / 1e6:.1f} MB, "
          f"tail {(entry['size'] - len(weekly)) // 1024} KB", flush=True)
    return entry


def main():
    weeks = {week: read_week(week) for week in WEEKS}
    topics, names = classify(weeks)
    questions = [q for qs in weeks.values() for q in qs]
    print(f"{len(questions)} questions, each with one of {len(topics)} topics", flush=True)
    if "--check" in sys.argv:
        return
    asked = [int(a) for a in sys.argv[1:]] or list(WEEKS)
    INDEX.parent.mkdir(exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        built = list(pool.map(lambda w: build_week(w, weeks[w], topics, names), asked))
    if len(asked) < len(WEEKS):
        return
    row = lambda items: "[\n" + ",\n".join("  " + json.dumps(i, ensure_ascii=False, separators=(",", ":")) for i in items) + "\n ]"
    index = [{k: q[k] for k in ("id", "week", "number", "exam", "topic", "also", "fingerprint")} for q in questions]
    assert sum(Counter(q["topic"] for q in index).values()) == len(index) == len({q["id"] for q in index})
    INDEX.write_text(f'{{\n "topics": {row([{"id": t["id"], "name": t["name"]} for t in topics])},\n "weeks": {row(built)},\n "questions": {row(index)}\n}}\n')
    json.loads(INDEX.read_text())
    print(f"wrote {INDEX.relative_to(ROOT)}, {INDEX.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
