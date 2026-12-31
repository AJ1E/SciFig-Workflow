"""Offline checks for the bilingual README, docs and gallery case pages."""

import argparse
import json
import posixpath
import re
import shlex
from html.parser import HTMLParser
from pathlib import Path
from runpy import run_path
from urllib.parse import unquote, urlsplit

import pytest
from markdown_it import MarkdownIt
from PIL import Image

from scifig_workflow import cli
from scifig_workflow.cases import CASES, make_data
from scifig_workflow.info import CASE_INFO
from scifig_workflow.workflow import COMPARISONS

ROOT = Path(__file__).resolve().parents[1]
MD = MarkdownIt().enable("table")


class Page(HTMLParser):
    """Read the rendered document, including links inside tables and raw HTML."""

    def __init__(self, path):
        super().__init__()
        self.links = []
        self.images = []
        self.anchors = set()
        self.heading = None
        self.href = None
        self.text = path.read_text(encoding="utf-8")
        tokens = MD.parse(self.text)
        self.commands = []
        for token in tokens:
            if token.type == "fence":
                for line in token.content.replace("\\\n", " ").splitlines():
                    if re.match(r"^\s*(scifig-workflow|python -m scifig_workflow)\s+", line):
                        self.commands.append(shlex.split(line, comments=True))
        self.feed(MD.renderer.render(tokens, MD.options, {}))

    def handle_starttag(self, tag, attrs):
        props = dict(attrs)
        if tag == "a" and "href" in props:
            self.href = props["href"]
            self.links.append(self.href)
        if tag == "img":
            self.images.append((props["src"], props.get("alt", ""), self.href))
        anchor = props.get("id") or (tag == "a" and props.get("name"))
        if anchor:
            self.anchors.add(anchor)
        if re.fullmatch("h[1-6]", tag):
            self.heading = ""

    def handle_data(self, data):
        if self.heading is not None:
            self.heading += data

    def handle_endtag(self, tag):
        if tag == "a":
            self.href = None
        if re.fullmatch("h[1-6]", tag):
            slug = re.sub(r"[^\w -]", "", self.heading.lower()).replace(" ", "-")
            anchor = slug
            i = 0
            while anchor in self.anchors:
                i += 1
                anchor = f"{slug}-{i}"
            self.anchors.add(anchor)
            self.heading = None


@pytest.fixture(scope="module")
def pages():
    paths = [p for pattern in ("README*.md", "docs/*.md", "docs/cases/*.md")
             for p in ROOT.glob(pattern)]
    return {p.relative_to(ROOT).as_posix(): Page(p) for p in paths}


def local(page, url):
    parts = urlsplit(url)
    if parts.scheme or parts.netloc:
        return None
    if not parts.path:
        return page
    return posixpath.normpath(posixpath.join(posixpath.dirname(page), unquote(parts.path)))


def test_translations(pages):
    assert {"README.md", "README.zh-CN.md"} <= pages.keys()
    for path, page in pages.items():
        other = (path.removesuffix(".zh-CN.md") + ".md" if path.endswith(".zh-CN.md")
                 else path.removesuffix(".md") + ".zh-CN.md")
        assert other in pages and other in {local(path, url) for url in page.links}, path
    case_pages = {p for p in pages if p.startswith("docs/cases/")}
    assert case_pages == {f"docs/cases/{key}{suffix}" for key in CASES
                          for suffix in (".md", ".zh-CN.md")}


def test_local_links(pages):
    broken = []
    for path, page in pages.items():
        for url in page.links + [src for src, _, _ in page.images]:
            target = local(path, url)
            if target is None:
                continue
            if not url or not (ROOT / target).exists():
                broken.append((path, url))
                continue
            # Windows usually ignores case but a Linux checkout will not.
            assert (ROOT / target).resolve().relative_to(ROOT).as_posix() == target, (path, url)
            fragment = unquote(urlsplit(url).fragment)
            if fragment and target in pages:
                assert fragment in pages[target].anchors, (path, url)
    assert not broken, "\n".join(f"{path} -> {url}" for path, url in broken)


def test_images(pages):
    for path, page in pages.items():
        for src, alt, link in page.images:
            assert alt.strip(), (path, src)
            if path.startswith(("docs/cases/", "docs/gallery.", "docs/comparison.")):
                assert link, (path, src)
            target = local(path, src)
            if target and target.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".gif")):
                with Image.open(ROOT / target) as image:
                    image.verify()


@pytest.mark.parametrize("suffix", [".md", ".zh-CN.md"])
def test_gallery_navigation_and_examples(pages, suffix):
    gallery = f"docs/gallery{suffix}"
    comparison = f"docs/comparison{suffix}"
    previews = {(local(gallery, src), local(gallery, link))
                for src, _, link in pages[gallery].images if link}
    assert previews == {(f"gallery/{key}/thumb.png", f"docs/cases/{key}{suffix}") for key in CASES}
    paired = {(local(comparison, src), local(comparison, link))
              for src, _, link in pages[comparison].images if link}
    assert paired == {(f"gallery/{key}/{file}", f"gallery/{key}/{file}")
                      for key in COMPARISONS for file in ("baseline.png", "figure.png")}
    for key in CASES:
        path = f"docs/cases/{key}{suffix}"
        page = pages[path]
        assert [local(path, src) for src, _, _ in page.images] == [f"gallery/{key}/figure.png"]
        assets = {local(path, url) for url in page.links}
        assert {f"gallery/{key}/{file}" for file in (
            "figure.png", "figure.pdf", "figure.svg", "outlined.svg", "manifest.json", "data.csv"
        )} <= assets
        assert "src/scifig_workflow/cases.py" in assets
        assert all(f"`{field}`" in page.text for field in make_data(key)[0]), path
        cmd = ["scifig-workflow", "gallery", "--case", key]
        assert cmd + ["--out", "figures"] in page.commands
        assert cmd + ["--input", "MY.csv", "--out", "figures-custom"] in page.commands
        assert (cmd + ["--out", "figures"] in pages[comparison].commands) == (key in COMPARISONS)


def test_cli_syntax(pages, monkeypatch):
    """Exercise the real option parser without writing output or running shell code."""
    parse = argparse.ArgumentParser.parse_args

    class Parsed(Exception):
        pass

    def parse_only(parser, *args, **kwargs):
        opts = parse(parser, *args, **kwargs)
        raise Parsed(opts)

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", parse_only)
    for path, page in pages.items():
        for command in page.commands:
            argv = command[1:] if command[0] == "scifig-workflow" else command[3:]
            if argv in (["--help"], ["--version"]) or "--help" in argv:
                continue
            with pytest.raises(Parsed) as result:
                cli.main(argv)
            opts = result.value.args[0]
            if opts.action == "gallery":
                if opts.input is not None:
                    assert opts.case in CASES
                if path.startswith("docs/cases/"):
                    assert opts.case == Path(path).name.split(".")[0]


def test_generated_pages_and_metadata(pages):
    catalog = run_path(str(ROOT / "tools/catalog.py"))
    assert set(catalog["CASES"]) == CASES.keys() == CASE_INFO.keys()
    assert set(catalog["COMPARISONS"]) == COMPARISONS
    for path, expected in catalog["build"]():
        assert pages[path.relative_to(ROOT).as_posix()].text == expected, "Run python tools/catalog.py"
    for key, info in CASE_INFO.items():
        manifest = json.loads((ROOT / "gallery" / key / "manifest.json").read_text(encoding="utf-8"))
        assert manifest["case"] == key and manifest["synthetic"] and manifest["seed"] == 42
        assert all(manifest[field] == info[field] for field in ("statistic", "processing"))
