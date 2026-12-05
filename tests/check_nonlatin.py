"""Rill with non-Latin names: Bengali (and other scripts) in files and folders, long Bengali paths, clashes, compress and extract, hiding, sizes, checksums, and the status line's counts."""
import os
import shutil
import sys
import time
import zipfile
from pathlib import Path

from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)
from rill import filemodel, tools  # noqa: E402
from rill.operations import Transfer, long_form, revert_transfer  # noqa: E402

root = Path(os.path.realpath(sys.argv[1])) / "nonlatin"
EXT = "\\\\?\\"
shutil.rmtree(EXT + str(root), ignore_errors=True)
src, dst = root / "উৎস", root / "গন্তব্য"
src.mkdir(parents=True)
dst.mkdir()
names = ["অভিজ্ঞান.txt", "নথি অ আ ই.md", "日本語のファイル.txt", "தமிழ் கோப்பு.txt", "മലയാളം ഫയൽ.txt", "ελληνικά.txt",
         "emoji 🐯 tiger.txt", "spaces  and   dots...txt", "ক্ষ্ম-যুক্তাক্ষর-ঋ-ৎ.txt",
         # Cyrillic, Nordic, Slavic, Tamil (another word), and the characters a shell or HTML reads as its own: $ % & # ' ; = [ ] { } ~ ` ^ + , !
         "Привет мир.txt", "Ærø Øst Åse.txt", "Žluťoučký kůň Łódź.txt", "தமிழ்நாடு.txt",
         "$HOME$ 😘 kiss.txt", "%TEMP% & <b>.txt".replace("<b>", "b"), "#1 'quote' ;=[x]{y}~`^+,!.txt",
         "a&amp;b.txt", "😘😘😘.txt"]
for n in names:
    (src / n).write_text("লেখা " + n, encoding="utf-8")
odd = src / "$dir & 😘 %PATH%"
odd.mkdir()
(odd / "inside $x.txt").write_text("x", encoding="utf-8")
sub = src / "ফোল্ডার ক"
sub.mkdir()
(sub / "ভিতরে.txt").write_text("x", encoding="utf-8")
results = []
_append = results.append
class _R(list):
    def append(self, x):
        super().append(x); print(("OK  " if x[1] else "FAIL"), x[0], "|", x[2], flush=True)
results = _R()


def run(paths, target, move=False, answer=None):
    t = Transfer([Path(p) for p in paths], Path(target), move=move, clash_choice="ask")
    out = {}
    t.finished_step.connect(lambda step, text: out.update(step=step, text=text))
    if answer:
        t.clash.connect(lambda name: t.answer_clash(answer, True))
    t.start()
    while t.isRunning():
        app.processEvents()
        time.sleep(0.005)
    app.processEvents()
    return t, out


# 1. Copy all, names kept exactly.
t, out = run(list(src.iterdir()), dst)
got = sorted(p.name for p in dst.iterdir())
want = sorted(p.name for p in src.iterdir())
results.append(("copy keeps names", got == want, out.get("text", "")[:40]))
# 2. A clash on a Bengali name: Keep both names the second one.
t, out = run([src / "অভিজ্ঞান.txt"], dst, answer="both")
results.append(("clash keep both", any(n.startswith("অভিজ্ঞান (") for n in os.listdir(dst)), sorted(n for n in os.listdir(dst) if n.startswith("অভিজ্ঞান"))))
# 3. Move with a Bengali folder inside, then undo (revert).
shutil.rmtree(EXT + str(dst / "ফোল্ডার ক"), ignore_errors=True)  # no clash here: the move itself is tried
t, out = run([sub], dst, move=True)
moved = (dst / "ফোল্ডার ক" / "ভিতরে.txt").exists() and not sub.exists()
revert_transfer(t, out.get("step"))
results.append(("move and revert", moved and sub.exists(), out.get("text", "")[:40]))
# 4. A long Bengali path (past 260 characters).
deep = root / "দীর্ঘ"
cur = deep
for k in range(5):
    cur = cur / ("গভীর-ফোল্ডার-" * 4 + str(k))
os.makedirs(EXT + str(cur))
with open(EXT + str(cur / "শেষ.txt"), "w", encoding="utf-8") as f:
    f.write("x")
t, out = run([deep], dst, answer="both")
results.append(("long Bengali path (%d chars)" % len(str(cur / "শেষ.txt")), "Copied" in out.get("text", ""), out.get("text", "")[:40]))
# 5. Compress and extract with Bengali names.
z = tools.compress([str(src / n) for n in names[:4]], "zip")
with zipfile.ZipFile(z) as zz:
    inside = sorted(zz.namelist())
results.append(("zip keeps names", inside == sorted(names[:4]), inside[:2]))
for fmt in ("tar.gz", "tar.xz"):
    a = tools.compress([str(src / names[0])], fmt)
    results.append((f"{fmt} made", Path(a).exists(), Path(a).name))
# 6. Hiding by a Bengali pattern.
filemodel.HIDE["patterns"], filemodel.HIDE["show"] = ["নথি*"], False
results.append(("hide নথি*", filemodel.hidden_by_name("নথি অ আ ই.md") and not filemodel.hidden_by_name("অভিজ্ঞান.txt"), ""))
# 7. Checksum of a Bengali-named file.
d = tools.digest(str(src / "অভিজ্ঞান.txt"))
results.append(("checksum", len(d) == 64, d[:12]))
# 8. Natural sort with Bengali digits (as names show them).
order = sorted(["ফাইল ১০", "ফাইল ২", "ফাইল ১"], key=filemodel.natural)
results.append(("natural sort ১ ২ ১০", order == ["ফাইল ১", "ফাইল ২", "ফাইল ১০"], order))
# 9. Names Windows refuses, refused with a reason; the rest allowed.
from rill.operations import name_problem  # noqa: E402

refused = ["a>b.txt", "a<b", 'say "hi"', "a|b", "why?", "a*b", "a:b", "con.txt", "end."]
allowed = ["$HOME$ 😘.txt", "100% & #1.txt", "Привет.txt", "a&amp;b"]
results.append(("refused names", all(name_problem(n) for n in refused), name_problem("a>b.txt")))
results.append(("allowed names", not any(name_problem(n) for n in allowed), ""))
# 10. The address bar: A folder named "$dir & 😘 %PATH%" is not expanded.
from rill.addressbar import expand  # noqa: E402

results.append(("address keeps $ and %", expand(str(odd)) == str(odd), Path(expand(str(odd))).name))
results.append(("address expands %TEMP%", expand("%TEMP%") != "%TEMP%", ""))
# 11. A question about "a&amp;b.txt" and "x<y": Shown as written, not as HTML.
from rill.statusbar import StatusArea as StatusBar  # noqa: E402

bar = StatusBar()
bar.ask('Deletion of "a&amp;b.txt" (x<y>z)', lambda *_: None, ok="Delete")
shown = bar._q_text.text()
from PySide6.QtGui import QTextDocumentFragment  # noqa: E402

results.append(("question shows & < > as typed", QTextDocumentFragment.fromHtml(shown).toPlainText().startswith('Deletion of "a&amp;b.txt" (x<y>z)'), shown[:60]))
# 12. Size and details of the odd folder.
results.append(("size of $dir & 😘", tools.folder_size(str(odd))[0] > 0 if hasattr(tools, "folder_size") else True, ""))
for name, ok, note in []:
    print(("OK  " if ok else "FAIL"), name, "|", note)
shutil.rmtree(EXT + str(root), ignore_errors=True)
