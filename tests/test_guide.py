"""Checks the guide and the requirements against the code."""

import importlib.util
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from stepreel import cli

ROOT = Path(__file__).parent.parent
SITE = ROOT / "site"
PAGES = {language: (SITE / language / "index.html").read_text(encoding="utf-8") for language in ("ja", "en")}


def generated():
    spec = importlib.util.spec_from_file_location("build_site", ROOT / "scripts" / "build_site.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.GENERATED


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.sections, self.ids, self.links = [], set(), []
        self.feed(text)

    def handle_starttag(self, tag, attributes):
        values = dict(attributes)
        if tag == "section":
            self.sections.append(values.get("id"))
        self.ids.add(values.get("id"))
        self.links += [values[name] for name in ("href", "src", "poster") if name in values]


def test_both_languages_have_the_same_sections():
    ja, en = Page(PAGES["ja"]), Page(PAGES["en"])
    assert ja.sections == en.sections and len(ja.sections) >= 8
    for tag in ("<h3", "<li", "<tr", "<pre", "<figure"):
        assert PAGES["ja"].count(tag) == PAGES["en"].count(tag), tag


@pytest.mark.parametrize("path", ["index.html", "ja/index.html", "en/index.html"])
def test_links_inside_the_guide_work(path):
    page = Page((SITE / path).read_text(encoding="utf-8"))
    for link in page.links:
        if link.startswith("https://"):
            continue
        file, _, anchor = link.partition("#")
        if anchor and not file:
            assert anchor in page.ids, link
        elif file not in generated():
            target = (SITE / path).parent / file
            assert target.is_file() or (target / "index.html").is_file(), link


@pytest.mark.parametrize("text", [*PAGES.values(), *((ROOT / name).read_text(encoding="utf-8")
                                                     for name in ("README.md", "README.ja.md"))])
def test_commands_in_the_documents_exist(text, monkeypatch):
    """Every line that starts with `stepreel` must be understood by the command line."""
    lines = [re.sub(r"\s+#.*", "", line).split() for line in
             re.findall(r"^stepreel .*$", re.sub(r"</?(pre|code)>", "", text), re.M)]
    assert lines
    reached = []
    for name in ("new", "make_demo", "find_songs", "save_frame", "doctor", "make_plan", "make_video"):
        monkeypatch.setattr(cli, name, lambda *arguments: reached.append(1))
    monkeypatch.setattr(cli.project, "load", lambda folder: None)
    for line in lines:
        assert cli.main(line[1:]) == 0, line


def test_requirements_name_real_tests():
    text = (ROOT / "docs" / "requirements.md").read_text(encoding="utf-8")
    code = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "tests").glob("test_*.py"))
    named = set(re.findall(r"`(test_\w+)`", text))
    assert named and not {name for name in named if f"def {name}(" not in code}
    numbers = re.findall(r"^\| (REQ-\d+) \|.*\| (?:必須|推奨) \|", text, re.M)
    assert numbers == [f"REQ-{number:03}" for number in range(1, len(numbers) + 1)]
