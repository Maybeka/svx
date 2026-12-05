"""Documentation-site checks (install the optional docs extra)."""

import importlib.util
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit

import pytest

pytest.importorskip("markdown_it")
pytest.importorskip("pygments")
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("cookbook_site", ROOT / "docs/site/build.py")
site = importlib.util.module_from_spec(spec)
spec.loader.exec_module(site)


class Page(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.ids = set()
        self.links = []
        self.feed(content)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            assert attrs["id"] not in self.ids, f"Duplicate ID: {attrs['id']}"
            self.ids.add(attrs["id"])
        if tag in {"a", "img", "script", "link"}:
            self.links.append(attrs.get("href") or attrs.get("src") or "")


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    output = tmp_path_factory.mktemp("cookbook-site")
    stats = site.build(output)
    return output, stats


def test_complete_cookbook_and_projects_present(built):
    output, stats = built
    assert stats["pages"] >= 50
    assert len(list((output / "learn").glob("*.html"))) == 15
    assert "512" in (output / "examples/opentitan_uart/RESULTS.zh-CN.html").read_text(encoding="utf-8")
    guide = (output / "examples/opentitan_uart/README.zh-CN.html").read_text(encoding="utf-8")
    assert "Python 主导模式" in guide
    assert "uart_bridge.source.html" in guide
    assert "SvTypes" in (output / "learn/06.html").read_text(encoding="utf-8")


def test_release_links_to_the_published_centos_build_guide(built):
    output, _ = built
    guide = Path("tools/pyslang-centos7/README.md")
    release = Page((output / "docs/RELEASE.html").read_text(encoding="utf-8"))
    assert "../tools/pyslang-centos7/README.html" in release.links
    assert (output / site.destination(guide)).is_file()
    assert (output / "tools/pyslang-centos7/RELEASING.html").is_file()
    assert not site.permitted(Path("tools/internal/README.md"))
    assert not site.permitted(Path("tools/pyslang-centos7/dist/package.whl"))


def test_all_generated_links_and_fragments_resolve(built):
    output, _ = built
    pages = {path: Page(path.read_text(encoding="utf-8")) for path in output.rglob("*.html")}
    problems = []
    for path, page in pages.items():
        for url in page.links:
            parsed = urlsplit(url)
            if parsed.scheme or parsed.netloc:
                continue
            target = (path.parent / unquote(parsed.path)).resolve() if parsed.path else path
            if not target.is_file():
                problems.append(f"{path.relative_to(output)} -> {url}")
            elif parsed.fragment and target in pages and unquote(parsed.fragment) not in pages[target].ids:
                problems.append(f"{path.relative_to(output)} -> missing anchor {url}")
    assert not problems, "\n".join(problems)


def test_tables_have_static_scroll_containers_without_javascript(built):
    class Tables(HTMLParser):
        def __init__(self):
            super().__init__()
            self.divs = []
            self.count = 0

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "div":
                self.divs.append(attrs)
            if tag == "table":
                wrappers = [div for div in self.divs
                            if "table-wrap" in div.get("class", "").split()]
                assert len(wrappers) == 1
                assert wrappers[0].get("tabindex") == "0"
                self.count += 1

        def handle_endtag(self, tag):
            if tag == "div":
                self.divs.pop()

    output, _ = built
    count = 0
    for page in output.rglob("*.html"):
        parser = Tables()
        parser.feed(page.read_text(encoding="utf-8"))
        count += parser.count
    assert count > 10
    assert 'document.querySelectorAll("table")' not in (output / "assets/app.js").read_text(encoding="utf-8")


def test_source_paths_wrap_and_code_uses_the_configured_font(built):
    output, _ = built
    css = (output / "assets/style.css").read_text(encoding="utf-8")
    caption = re.search(r"\.source-caption\s*\{([^}]+)\}", css).group(1)
    code = re.search(r"\.highlight code\s*\{([^}]+)\}", css).group(1)
    assert "overflow-wrap: anywhere" in caption
    assert "font: inherit" in code


def test_highlighting_does_not_override_code_layout(built):
    output, _ = built
    syntax = (output / "assets/syntax.css").read_text(encoding="utf-8")
    assert ".highlight .k" in syntax
    assert not re.search(r"(?m)^pre\s*\{", syntax)


def test_search_is_local_and_includes_chapters_sources_and_examples(built):
    output, _ = built
    entries = json.loads((output / "search.json").read_text(encoding="utf-8"))
    assert any("类型化通道" in item["title"] for item in entries)
    assert any(item["source"] == "examples/opentitan_uart/model.py" for item in entries)
    assert all(not item["url"].startswith(("/", "http")) for item in entries)
    assert all((output / item["url"]).is_file() for item in entries)
    assert "http" not in (output / "assets/app.js").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["AGENTS.md", ".local-sim/run.py", "docs/review_test.md",
                                      "docs/SVX_MILESTONE_14.md", ".tmp/secret.md"])
def test_private_notes_are_excluded(name):
    assert not site.permitted(Path(name))


def test_repeat_build_does_not_modify_markdown(built):
    output, _ = built
    source = ROOT / site.COOKBOOK
    before = source.read_bytes(), source.stat().st_mtime_ns
    index = (output / "index.html").read_bytes()
    site.build(output)
    assert (source.read_bytes(), source.stat().st_mtime_ns) == before
    assert (output / "index.html").read_bytes() == index


def test_relative_links_support_subdirectory_hosting(built):
    output, _ = built
    for filename in ["index.html", "learn/11.html", "examples/opentitan_uart/README.zh-CN.html"]:
        page = Page((output / filename).read_text(encoding="utf-8"))
        assert all(not link.startswith("/") for link in page.links)
    assert site.relative("assets/style.css", "learn/03.html") == "../assets/style.css"



def test_site_is_independent_of_uvmx(tmp_path):
    (tmp_path / "uvmx.html").touch()
    site.build(tmp_path)
    assert not (tmp_path / "uvmx.html").exists()
    assert 'href="uvmx.html"' not in (tmp_path / "index.html").read_text(encoding="utf-8")
    entries = json.loads((tmp_path / "search.json").read_text(encoding="utf-8"))
    assert not any(entry["url"] == "uvmx.html" for entry in entries)
    assert "services-uvmx" not in (tmp_path / "implementation.html").read_text(encoding="utf-8")


def test_implementation_guide_has_paths_to_source_and_real_generated_examples(built):
    output, _ = built
    filename = site.IMPLEMENTATION_PAGE
    content = (output / filename).read_text(encoding="utf-8")
    page = Page(content)
    assert {"export", "startup", "objects", "fields", "concurrency", "services"} <= page.ids
    assert {"member-call", "fields-nested", "fields-augment", "fields-ref", "fields-ref-frame"} <= page.ids
    index = (output / "index.html").read_text(encoding="utf-8")
    assert f'href="{filename}"' in index
    assert 'src="assets/app.js"' in content and "assets/implementation.css" in page.links
    assert "不是本次网页构建重新跑过的仿真" in content
    assert "path_index" in content and "语义上对应" in content
    assert "直接编码 SvTypes 路径段" in content and "只有仿真器所属线程进入 DPI" in content
    assert "AGENTS.md" not in content and ".local-sim" not in content
    entries = json.loads((output / "search.json").read_text(encoding="utf-8"))
    assert any(entry["url"] == filename for entry in entries)
    # The source page and the case excerpt must be anchored to this exact line.
    source = Path("python/svx/field_storage.py")
    lines = (ROOT / source).read_text(encoding="utf-8").splitlines()
    number = next(i for i, line in enumerate(lines, 1) if "def _field_operation_wire(" in line)
    url = site.destination(source)
    assert f"{url}#L{number}" in page.links
    source_html = (output / url).read_text(encoding="utf-8")
    anchor_line = next(line for line in source_html.splitlines() if f'id="L{number}"' in line)
    assert "_field_operation_wire" in anchor_line


def test_source_line_anchors_preserve_leading_blank_lines():
    highlighted = site.code_html("\n\nvalue = 0\n", filename="source.py", anchors={3})
    assert 'id="L3"' in highlighted.splitlines()[2]
    assert "value" in highlighted.splitlines()[2]


def test_site_text_io_explicitly_uses_utf8(tmp_path, monkeypatch):
    output = tmp_path / "中文网站"
    read_text, write_text = Path.read_text, Path.write_text
    operations = []

    def read_utf8(path, *args, **kwargs):
        assert kwargs.get("encoding") == "utf-8", path
        operations.append("read")
        return read_text(path, *args, **kwargs)

    def write_utf8(path, *args, **kwargs):
        assert kwargs.get("encoding") == "utf-8", path
        operations.append("write")
        return write_text(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_text", read_utf8)
        patch.setattr(Path, "write_text", write_utf8)
        site.build(output)

    assert "read" in operations and "write" in operations
    assert "学习总览" in (output / "index.html").read_bytes().decode("utf-8")
    records = json.loads((output / "search.json").read_bytes().decode("utf-8"))
    assert any("类型化通道" in record["title"] for record in records)


def test_site_cli_handles_unicode_output_with_ascii_terminal(tmp_path):
    output = tmp_path / "中文网站"
    result = subprocess.run(
        [sys.executable, str(site.HERE / "build.py"), "--output", str(output)],
        env={**os.environ, "PYTHONIOENCODING": "ascii:strict"},
        capture_output=True, check=True,
    )
    status = json.loads(result.stdout.decode("ascii"))
    assert status["output"] == str(output.resolve())
    assert (output / "index.html").is_file()
