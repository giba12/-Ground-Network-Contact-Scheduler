"""Build the presentation as one self-contained page, for hosts that only admit inline CSS and JS.

Notional system · self-directed practice.

    python tools/build_page.py --out /path/to/build

Writes <out>/index.html (the markup of presentation/index.html with style.css and every script inlined, and no
<html>/<head>/<body> wrapper, because the Claude artifact host adds its own) and copies presentation/data/ to
<out>/data/. The page still loads its data with relative fetch() calls, so keep data/ beside index.html.
Run `python run_all.py` first so presentation/data/ is current.
"""
import argparse
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "presentation")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", required=True)
    p.add_argument("--title", help="page title (default: the <title> of presentation/index.html)")
    a = p.parse_args(argv)

    html = open(os.path.join(SRC, "index.html"), encoding="utf-8").read()
    title = a.title or re.search(r"<title>(.*?)</title>", html, re.S).group(1).strip()
    body = re.search(r"<body>(.*)</body>", html, re.S).group(1)
    scripts = re.findall(r'<script src="([^"]+)"></script>', body)
    body = re.sub(r"<script[^>]*>.*?</script>", "", body, flags=re.S).strip()
    assert scripts, "no <script src> tags found in index.html"

    css = open(os.path.join(SRC, "style.css"), encoding="utf-8").read()
    parts = ['<meta charset="utf-8">', f"<title>{title}</title>", f"<style>\n{css}\n</style>", body]
    for name in scripts:
        js = open(os.path.join(SRC, name), encoding="utf-8").read()
        assert "</script" not in js.lower(), f"{name} contains a closing script tag"
        parts.append(f"<script>\n{js}\n</script>")
    start = re.search(r"<script>(.*?)</script>", html[html.index("</main>"):], re.S)
    assert start and "Presentation.start" in start.group(1), "start script not found"
    parts.append(f"<script>{start.group(1)}</script>")

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "index.html"), "w", encoding="utf-8") as f:
        f.write("\n".join(parts) + "\n")
    dest = os.path.join(a.out, "data")
    if os.path.exists(dest):
        shutil.rmtree(dest)
    shutil.copytree(os.path.join(SRC, "data"), dest)
    size = os.path.getsize(os.path.join(a.out, "index.html"))
    print(f"wrote {a.out}/index.html ({size / 1024:.0f} KB, scripts: {', '.join(scripts)}) and data/", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
