"""Сборка отчёта для сдачи: Markdown -> HTML -> PDF (headless Edge).

Запуск: .venv/Scripts/python.exe scripts/build_submission_report.py
Не требует внешних зависимостей: печать PDF делает установленный Edge.
"""

from __future__ import annotations

import html
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT_MD = ROOT / "docs" / "REPORT.md"
OUT_DIR = ROOT / "submission" / "report"
HTML_PATH = OUT_DIR / "REPORT.html"
PDF_PATH = OUT_DIR / "REPORT.pdf"

EDGE_CANDIDATES = (
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
)

CSS = """
@page { size: A4; margin: 16mm 15mm; }
* { box-sizing: border-box; }
body {
  font-family: "Segoe UI", "PT Sans", Arial, sans-serif;
  color: #1f1d1a; line-height: 1.5; font-size: 10.5pt;
  margin: 0; background: #ffffff;
}
h1, h2, h3 { font-family: Georgia, "Times New Roman", serif; line-height: 1.2; }
h1 { font-size: 22pt; margin: 0 0 6mm; color: #171512; }
h2 {
  font-size: 14pt; margin: 7mm 0 3mm; padding-bottom: 1.5mm;
  border-bottom: 1.5px solid #d9a441; color: #171512;
  page-break-after: avoid;
}
h3 { font-size: 11.5pt; margin: 5mm 0 2mm; page-break-after: avoid; }
p { margin: 0 0 2.5mm; }
ul, ol { margin: 0 0 3mm; padding-left: 6mm; }
li { margin-bottom: 1.2mm; }
blockquote {
  margin: 0 0 4mm; padding: 3mm 4mm; background: #fbf4e6;
  border-left: 3px solid #d9a441; color: #4a4135;
}
table {
  width: 100%; border-collapse: collapse; margin: 2mm 0 4mm;
  font-size: 9.5pt; page-break-inside: auto;
}
th, td { border: 1px solid #d8d2c7; padding: 1.6mm 2mm; text-align: left; vertical-align: top; }
th { background: #f4efe5; font-weight: 600; }
tr { page-break-inside: avoid; }
code {
  font-family: Consolas, "Courier New", monospace; font-size: 9pt;
  background: #f4efe5; padding: 0.2mm 1mm; border-radius: 1mm;
}
pre {
  background: #f7f3ea; border: 1px solid #e3dbcc; border-radius: 2mm;
  padding: 3mm 4mm; overflow: hidden; page-break-inside: avoid;
}
pre code { background: none; padding: 0; font-size: 8.8pt; }
hr { border: none; border-top: 1px solid #d8d2c7; margin: 6mm 0; }
a { color: #8a5a00; text-decoration: none; }
strong { color: #171512; }
"""


def inline(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(
        r"\[([^\]]+)\]\(([^)]+)\)",
        r'<a href="\2">\1</a>',
        text,
    )
    return text


def split_table_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def is_table_separator(line: str) -> bool:
    cells = split_table_row(line)
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells)


def markdown_to_html(md: str) -> str:
    lines = md.splitlines()
    out: list[str] = []
    i = 0
    list_kind: str | None = None

    def close_list() -> None:
        nonlocal list_kind
        if list_kind:
            out.append(f"</{list_kind}>")
            list_kind = None

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if stripped.startswith("```"):
            close_list()
            i += 1
            code: list[str] = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            out.append("<pre><code>" + html.escape("\n".join(code)) + "</code></pre>")
            continue

        if not stripped:
            close_list()
            i += 1
            continue

        if stripped.startswith("|") and i + 1 < len(lines) and is_table_separator(lines[i + 1]):
            close_list()
            header = split_table_row(stripped)
            i += 2
            rows: list[list[str]] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(split_table_row(lines[i].strip()))
                i += 1
            out.append("<table><thead><tr>")
            out.extend(f"<th>{inline(cell)}</th>" for cell in header)
            out.append("</tr></thead><tbody>")
            for row in rows:
                out.append("<tr>")
                out.extend(f"<td>{inline(cell)}</td>" for cell in row)
                out.append("</tr>")
            out.append("</tbody></table>")
            continue

        heading = re.match(r"^(#{1,3})\s+(.*)$", stripped)
        if heading:
            close_list()
            level = len(heading.group(1))
            out.append(f"<h{level}>{inline(heading.group(2))}</h{level}>")
            i += 1
            continue

        if re.fullmatch(r"-{3,}", stripped):
            close_list()
            out.append("<hr>")
            i += 1
            continue

        if stripped.startswith("> "):
            close_list()
            quote: list[str] = []
            while i < len(lines) and lines[i].strip().startswith("> "):
                quote.append(lines[i].strip()[2:])
                i += 1
            out.append("<blockquote>" + inline(" ".join(quote)) + "</blockquote>")
            continue

        bullet = re.match(r"^\s*[-*]\s+(.*)$", line)
        ordered = re.match(r"^\s*\d+\.\s+(.*)$", line)
        if bullet or ordered:
            kind = "ul" if bullet else "ol"
            if list_kind != kind:
                close_list()
                out.append(f"<{kind}>")
                list_kind = kind
            parts = [(bullet or ordered).group(1)]
            i += 1
            # Продолжения пункта (с отступом) — часть того же <li>.
            while i < len(lines):
                nxt = lines[i]
                nxt_stripped = nxt.strip()
                if not nxt_stripped or not nxt[:1].isspace():
                    break
                if (
                    nxt_stripped.startswith(("#", ">", "|", "```"))
                    or re.match(r"^\s*[-*]\s+", nxt)
                    or re.match(r"^\s*\d+\.\s+", nxt)
                    or re.fullmatch(r"-{3,}", nxt_stripped)
                ):
                    break
                parts.append(nxt_stripped)
                i += 1
            out.append(f"<li>{inline(' '.join(parts))}</li>")
            continue

        close_list()
        paragraph: list[str] = [stripped]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt.startswith(("#", ">", "|", "```"))
                or re.match(r"^\s*[-*]\s+", lines[i])
                or re.match(r"^\s*\d+\.\s+", lines[i])
                or re.fullmatch(r"-{3,}", nxt)
            ):
                break
            paragraph.append(nxt)
            i += 1
        out.append("<p>" + inline(" ".join(paragraph)) + "</p>")

    close_list()
    return "\n".join(out)


def build_html(body: str) -> str:
    return (
        "<!doctype html><html lang=\"ru\"><head><meta charset=\"utf-8\">"
        "<title>Отчёт — «Толк»</title>"
        f"<style>{CSS}</style></head><body>{body}</body></html>"
    )


def find_edge() -> Path | None:
    for candidate in EDGE_CANDIDATES:
        if candidate.exists():
            return candidate
    return None


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    if not REPORT_MD.exists():
        print(f"Нет файла {REPORT_MD}", file=sys.stderr)
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    report_text = REPORT_MD.read_text(encoding="utf-8")
    (OUT_DIR / "REPORT.md").write_text(report_text, encoding="utf-8")
    body = markdown_to_html(report_text)
    HTML_PATH.write_text(build_html(body), encoding="utf-8")
    print(f"HTML: {HTML_PATH}")

    edge = find_edge()
    if edge is None:
        print("Edge не найден — PDF не собран, HTML готов.", file=sys.stderr)
        return 2

    html_url = HTML_PATH.as_uri()
    PDF_PATH.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(prefix="tolk-pdf-") as profile:
        command = [
            str(edge),
            "--headless",
            "--disable-gpu",
            "--no-sandbox",
            "--no-first-run",
            f"--user-data-dir={profile}",
            f"--print-to-pdf={PDF_PATH}",
            "--no-pdf-header-footer",
            html_url,
        ]
        result = subprocess.run(  # noqa: S603 — аргументы фиксированы, path неизменен
            command, capture_output=True, text=True, timeout=120
        )
        # Edge-Launcher возвращает управление раньше, чем записан PDF.
        for _ in range(30):
            if PDF_PATH.exists() and PDF_PATH.stat().st_size > 0:
                break
            time.sleep(0.5)
    if not PDF_PATH.exists() or PDF_PATH.stat().st_size == 0:
        print("Не удалось собрать PDF.", file=sys.stderr)
        print(result.stdout[-2000:], result.stderr[-2000:], file=sys.stderr)
        return 3
    print(f"PDF: {PDF_PATH} ({PDF_PATH.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
