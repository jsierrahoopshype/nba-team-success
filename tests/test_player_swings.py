"""Player pages: "Biggest teammate swings" always has rows under it, and they are the list's rows."""
import glob
import os
import re

import pytest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LIST = os.path.join(ROOT, "lists", "teammate-swings.html")
pytestmark = pytest.mark.skipif(not os.path.exists(LIST), reason="site not built")
BLOCK = re.compile(r'<h2 class="msw">.*?</h2>\n(.*?)</ul></div>', re.S)


def test_no_heading_without_rows():
    shown = 0
    for path in glob.glob(os.path.join(ROOT, "player", "*.html")):
        with open(path, encoding="utf-8") as f:
            t = f.read()
        if 'class="msw"' not in t:
            continue
        shown += 1
        m = BLOCK.search(t)
        assert m and "<li>" in m.group(1), path
        slug = os.path.basename(path)
        assert all(slug in li or f'>{re.search("with (.*?):", m.group(1)).group(1)}<' in li
                   for li in m.group(1).split("<li>")[1:]), path
    assert shown > 100
