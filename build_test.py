"""Checks that the generated résumé outputs are correct and machine-readable.

Run with: python -m pytest -q
The PDF reading-order test is skipped when WeasyPrint is not installed.
"""

import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("EMAIL_ADDRESS", "kazemi.soroush@gmail.com")
os.environ.setdefault("HOMEPAGE", "www.linkedin.com/in/kazemisoroush")

import build

HERE = Path(build.__file__).parent


@pytest.fixture(scope="session", autouse=True)
def built():
    build.main()


def read(name):
    return (HERE / name).read_text()


def test_json_resume_is_valid_and_ordered():
    r = json.loads(read("resume.json"))
    assert r["basics"]["name"] == "Soroush Kazemi"
    assert r["work"][0]["name"] == "10x Labs"
    assert r["work"][0]["position"] == "Technical Director, Energy"
    assert r["work"][0]["highlights"], "the current role should have highlights"
    # A skill group with a parenthesised list stays as one keyword group.
    assert any("AWS (EKS" in kw for sk in r["skills"] for kw in sk["keywords"])


def test_plain_text_has_all_sections():
    t = read("resume.txt")
    for token in ("SUMMARY", "EXPERIENCE", "SKILLS", "EDUCATION",
                  "Macquarie Group", "Senior Manager"):
        assert token in t


def test_page_values_are_autoescaped():
    """The reason the pages are templated: a value cannot break out into markup."""
    import copy
    import yaml
    data = copy.deepcopy(yaml.safe_load((HERE / "content.yaml").read_text()))
    data["name"] = "<script>alert(1)</script>"
    contact = build.read_contact()
    for page in (build.render_html(data, contact), build.render_print_html(data, contact)):
        assert "<script>alert(1)</script>" not in page
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page


def test_homepage_has_person_data():
    html = read("index.html")
    assert "application/ld+json" in html
    assert '"@type": "Person"' in html
    assert '"jobTitle": "Technology Leader"' in html


def test_llms_points_to_the_files():
    t = read("llms.txt")
    assert "resume.json" in t
    assert "resume.pdf" in t
    assert "resume.txt" in t


def test_pdf_reads_top_to_bottom():
    pdf = HERE / "resume.pdf"
    if not pdf.exists():
        pytest.skip("resume.pdf not generated (WeasyPrint not installed)")
    from pypdf import PdfReader
    text = "\n".join(p.extract_text() for p in PdfReader(str(pdf)).pages)
    i_macquarie = text.find("Senior Manager")
    i_macquarie_bullet = text.find("Led the design and delivery")
    i_evergen = text.find("Lead Software Engineer")
    assert i_macquarie != -1 and i_macquarie_bullet != -1 and i_evergen != -1
    assert i_macquarie < i_macquarie_bullet < i_evergen, \
        "the Macquarie bullet must sit under Macquarie and before Evergen"


def test_docx_has_sections_and_reads_in_order():
    docx_path = HERE / "resume.docx"
    if not docx_path.exists():
        pytest.skip("resume.docx not generated (python-docx not installed)")
    from docx import Document
    text = "\n".join(p.text for p in Document(str(docx_path)).paragraphs)
    for token in ("Experience", "Skills", "Education", "Macquarie Group", "Senior Manager"):
        assert token in text
    i_role = text.find("Senior Manager")
    i_bullet = text.find("Led the design and delivery")
    i_evergen = text.find("Lead Software Engineer")
    assert i_role != -1 and i_bullet != -1 and i_evergen != -1
    assert i_role < i_bullet < i_evergen, \
        "the Macquarie bullet must sit under Macquarie and before Evergen"
