#!/usr/bin/env python3
"""Render the résumé site and PDF from content.yaml.

content.yaml is the single source of truth. This script generates:
  - index.html         the portfolio homepage (with schema.org Person data)
  - resume.json        the résumé in the JSON Resume schema
  - resume.txt         a plain-text résumé
  - llms.txt           a discovery file for AI agents
  - resume.docx        a Word résumé (if python-docx is installed)
  - resume-print.html  a print-format document
  - resume.pdf         a tagged PDF from resume-print.html via WeasyPrint (if installed)

Contact details are read from the environment (PHONE_NUMBER / EMAIL_ADDRESS /
HOMEPAGE) at build time, so nothing personal lives in the source. Any value that
is unset is simply omitted.

Usage: python build.py
"""

import json
import os
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader
from markupsafe import Markup

HERE = Path(__file__).parent


def read_contact():
    return {
        "email": os.environ.get("EMAIL_ADDRESS", "").strip(),
        "homepage": os.environ.get("HOMEPAGE", "").strip(),
        "phone": os.environ.get("PHONE_NUMBER", "").strip(),
    }


def strip_scheme(url):
    return str(url).replace("https://", "").replace("http://", "").rstrip("/")


def homepage_url(contact):
    return "https://" + strip_scheme(contact["homepage"])


def is_present(end):
    return str(end).strip().lower() == "present"


def contact_items(data, contact):
    """Optional contact fields in order: phone, email, LinkedIn, GitHub."""
    items = []
    if contact["phone"]:
        items.append(contact["phone"])
    if contact["email"]:
        items.append(contact["email"])
    if contact["homepage"]:
        items.append(strip_scheme(contact["homepage"]))
    items.append(strip_scheme(data["github"]))
    return items


def experience_dateline(e):
    """'Start - End | City, Country' for one role, in plain text."""
    end = "Present" if is_present(e["end"]) else e["end"]
    return str(e["start"]) + " - " + str(end) + " | " + e["city"] + ", " + e["country"]


COUNTRY_CODE = {"Australia": "AU", "Iran": "IR"}


def ccode(country):
    return COUNTRY_CODE.get(country, str(country)[:2].upper())


def split_commas(s):
    """Split on top-level commas, keeping commas inside parentheses together."""
    out, depth, cur = [], 0, ""
    for ch in str(s):
        if ch == "(":
            depth += 1
            cur += ch
        elif ch == ")":
            depth -= 1
            cur += ch
        elif ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def stack(tech):
    return " · ".join(split_commas(tech))


MONTHS = {"jan": "01", "feb": "02", "mar": "03", "apr": "04", "may": "05",
          "jun": "06", "jul": "07", "aug": "08", "sep": "09", "oct": "10",
          "nov": "11", "dec": "12"}


def iso_date(s):
    """'Jan 2024' -> '2024-01', '2014' -> '2014', 'Present' -> ''."""
    s = str(s).strip()
    if is_present(s):
        return ""
    parts = s.split()
    if len(parts) == 2 and parts[0][:3].lower() in MONTHS:
        return parts[1] + "-" + MONTHS[parts[0][:3].lower()]
    return s


def split_location(loc):
    """'Sydney, NSW' -> ('Sydney', 'NSW')."""
    bits = [b.strip() for b in str(loc).split(",")]
    return bits[0], (bits[1] if len(bits) > 1 else "")


def skill_keywords(data):
    kws = []
    for sk in data["skills"]:
        kws.extend(split_commas(sk["items"]))
    return kws


BASE_URL = "https://kazemisoroush.github.io/resume/"


# ===========================================================================
# Templates
# ===========================================================================

# Autoescaping is the point of using Jinja here: every value interpolated into
# a page is escaped by default, so escaping can no longer be forgotten on one
# field out of a hundred. Anything deliberately raw is wrapped in Markup().
ENV = Environment(
    loader=FileSystemLoader(str(HERE / "templates")),
    autoescape=True,
    trim_blocks=True,
    lstrip_blocks=True,
    keep_trailing_newline=True,
)
ENV.filters["stack"] = stack
ENV.filters["ccode"] = ccode
ENV.globals["is_present"] = is_present


def asset(name):
    """Read a CSS/JS asset to inline into a page, exempt from autoescaping."""
    return Markup((HERE / "assets" / name).read_text())


# ===========================================================================
# Structured data (for AI, agents, scrapers, and ATS)
# ===========================================================================

def render_json_resume(data, contact):
    """The résumé in the JSON Resume schema (https://jsonresume.org)."""
    city, region = split_location(data["location"])
    basics = {
        "name": data["name"],
        "label": data["title"],
        "summary": " ".join(data["about"]),
        "url": BASE_URL,
        "location": {"city": city, "region": region, "countryCode": ccode(data["country"])},
        "profiles": [],
    }
    if contact["email"]:
        basics["email"] = contact["email"]
    if contact["phone"]:
        basics["phone"] = contact["phone"]
    if contact["homepage"]:
        hp = strip_scheme(contact["homepage"])
        basics["profiles"].append({"network": "LinkedIn", "url": homepage_url(contact), "username": hp.split("/")[-1]})
    basics["profiles"].append({"network": "GitHub", "url": data["github"], "username": strip_scheme(data["github"]).split("/")[-1]})

    work = []
    for e in data["experience"]:
        item = {
            "name": e["org"],
            "position": e["role"],
            "location": e["city"] + ", " + e["country"],
            "startDate": iso_date(e["start"]),
            "summary": e["summary"],
            "highlights": list(e.get("bullets") or []),
        }
        end = iso_date(e["end"])
        if end:
            item["endDate"] = end
        if e.get("tech"):
            item["keywords"] = split_commas(e["tech"])
        work.append(item)

    education = [{
        "institution": ed["org"],
        "studyType": ed["degree"],
        "area": ed["detail"],
        "startDate": iso_date(ed["start"]),
        "endDate": iso_date(ed["end"]),
        "location": ed["city"] + ", " + ed["country"],
    } for ed in data["education"]]

    skills = [{"name": sk["label"], "keywords": split_commas(sk["items"])} for sk in data["skills"]]

    resume = {
        "$schema": "https://raw.githubusercontent.com/jsonresume/resume-schema/v1.0.0/schema.json",
        "basics": basics,
        "work": work,
        "education": education,
        "skills": skills,
        "meta": {"canonical": BASE_URL + "resume.json", "version": "1.0.0"},
    }
    return json.dumps(resume, indent=2, ensure_ascii=False) + "\n"


def render_jsonld(data, contact):
    """A schema.org Person block for the homepage."""
    city, region = split_location(data["location"])
    person = {
        "@context": "https://schema.org",
        "@type": "Person",
        "name": data["name"],
        "jobTitle": data["title"],
        "worksFor": {"@type": "Organization", "name": data["experience"][0]["org"]},
        "address": {"@type": "PostalAddress", "addressLocality": city, "addressRegion": region, "addressCountry": ccode(data["country"])},
        "url": BASE_URL,
        "alumniOf": {"@type": "CollegeOrUniversity", "name": data["education"][0]["org"]},
        "knowsAbout": skill_keywords(data),
        "sameAs": [],
    }
    if contact["email"]:
        person["email"] = contact["email"]
    if contact["homepage"]:
        person["sameAs"].append(homepage_url(contact))
    person["sameAs"].append(data["github"])
    payload = json.dumps(person, indent=2, ensure_ascii=False)
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return '<script type="application/ld+json">\n' + payload + '\n</script>\n'


def render_text(data, contact):
    """A plain-text résumé, laid out top to bottom for any parser."""
    out = [data["name"], data["title"], data["location"] + ", " + data["country"]]
    out.append(" | ".join(contact_items(data, contact)))
    out += ["", "SUMMARY"] + list(data["about"])
    out += ["", "EXPERIENCE"]
    for e in data["experience"]:
        out.append(e["role"] + ", " + e["org"])
        out.append(experience_dateline(e))
        out.append(e["summary"])
        for b in (e.get("bullets") or []):
            out.append("- " + b)
        if e.get("tech"):
            out.append("Tech: " + ", ".join(split_commas(e["tech"])))
        out.append("")
    out.append("SKILLS")
    for sk in data["skills"]:
        out.append(sk["label"] + ": " + sk["items"])
    out += ["", "EDUCATION"]
    for ed in data["education"]:
        out.append(ed["degree"] + ", " + ed["org"])
        out.append(str(ed["start"]) + " - " + str(ed["end"]) + " | " + ed["detail"])
    return "\n".join(out).rstrip() + "\n"


def render_llms(data, contact):
    """An llms.txt so AI agents can find the structured résumé."""
    exp0 = data["experience"][0]
    out = ["# " + data["name"] + ", " + data["title"], "",
           exp0["role"] + " at " + exp0["org"] + ", based in " + data["location"] + ", " + data["country"] + ".",
           "", "## Résumé files",
           "- [PDF](" + BASE_URL + "resume.pdf)",
           "- [JSON Resume](" + BASE_URL + "resume.json)",
           "- [Plain text](" + BASE_URL + "resume.txt)",
           "- [Homepage](" + BASE_URL + ")",
           "", "## Summary"] + list(data["about"])
    return "\n".join(out) + "\n"


# ===========================================================================
# Homepage (GitHub Pages)
# ===========================================================================

def render_html(data, contact):
    """The portfolio homepage."""
    links = [{"text": "GitHub", "href": data["github"], "external": True}]
    if contact["homepage"]:
        links.append({"text": "LinkedIn", "href": homepage_url(contact), "external": True})
    if contact["email"]:
        links.append({"text": "Email", "href": "mailto:" + contact["email"], "external": False})
    return ENV.get_template("index.html.j2").render(
        data,
        links=links,
        site_css=asset("site.css"),
        site_js=asset("site.js"),
        jsonld=Markup(render_jsonld(data, contact)),
    )


# ===========================================================================
# Print document (PDF via WeasyPrint)
# ===========================================================================

def render_print_html(data, contact, json_href="resume.json"):
    """The print document WeasyPrint turns into resume.pdf."""
    items = []
    if contact["phone"]:
        items.append({"text": contact["phone"], "href": ""})
    if contact["email"]:
        items.append({"text": contact["email"], "href": "mailto:" + contact["email"]})
    if contact["homepage"]:
        items.append({"text": strip_scheme(contact["homepage"]), "href": homepage_url(contact)})
    items.append({"text": strip_scheme(data["github"]), "href": data["github"]})
    return ENV.get_template("print.html.j2").render(
        data,
        contact_links=items,
        summary=" ".join(data["about"]),
        keywords=", ".join(skill_keywords(data)),
        json_href=json_href,
        print_css=asset("print.css"),
    )


# ===========================================================================
# Word document (.docx)
# ===========================================================================

def build_docx(data, contact):
    """Build a Word résumé as a python-docx Document, single column and in order."""
    from docx import Document
    from docx.shared import Pt, RGBColor

    accent = RGBColor(0xB0, 0x65, 0x1E)
    muted = RGBColor(0x6A, 0x71, 0x80)
    doc = Document()
    normal = doc.styles["Normal"].font
    normal.name = "Calibri"
    normal.size = Pt(10.5)

    name = doc.add_paragraph().add_run(data["name"])
    name.bold = True
    name.font.size = Pt(22)

    role = doc.add_paragraph().add_run(data["eyebrow"])
    role.bold = True
    role.font.size = Pt(9)
    role.font.color.rgb = accent

    bits = [data["location"] + ", " + data["country"]] + contact_items(data, contact)
    c = doc.add_paragraph().add_run(" | ".join(bits))
    c.font.size = Pt(9)
    c.font.color.rgb = muted

    doc.add_paragraph(" ".join(data["about"]))

    def dated(text):
        run = doc.add_paragraph().add_run(text)
        run.italic = True
        run.font.size = Pt(9)
        run.font.color.rgb = muted

    doc.add_heading("Experience", level=1)
    for e in data["experience"]:
        doc.add_paragraph().add_run(e["role"] + ", " + e["org"]).bold = True
        dated(experience_dateline(e))
        doc.add_paragraph(e["summary"])
        for b in (e.get("bullets") or []):
            doc.add_paragraph(b, style="List Bullet")
        if e.get("tech"):
            tech = doc.add_paragraph().add_run("Tech: " + ", ".join(split_commas(e["tech"])))
            tech.font.size = Pt(9)
            tech.font.color.rgb = muted

    doc.add_heading("Skills", level=1)
    for sk in data["skills"]:
        p = doc.add_paragraph()
        p.add_run(sk["label"] + ": ").bold = True
        p.add_run(sk["items"])

    doc.add_heading("Education", level=1)
    for ed in data["education"]:
        doc.add_paragraph().add_run(ed["degree"] + ", " + ed["org"]).bold = True
        dated(str(ed["start"]) + " - " + str(ed["end"]) + " | " + ed["detail"])

    return doc


def main():
    data = yaml.safe_load((HERE / "content.yaml").read_text())
    contact = read_contact()
    (HERE / "index.html").write_text(render_html(data, contact))
    # resume.json is written first so the PDF can attach it.
    (HERE / "resume.json").write_text(render_json_resume(data, contact))
    (HERE / "resume.txt").write_text(render_text(data, contact))
    (HERE / "llms.txt").write_text(render_llms(data, contact))
    print_html = render_print_html(data, contact)
    (HERE / "resume-print.html").write_text(print_html)
    made = ["index.html", "resume.json", "resume.txt", "llms.txt", "resume-print.html"]
    try:
        build_docx(data, contact).save(str(HERE / "resume.docx"))
        made.append("resume.docx")
    except ImportError:
        pass
    try:
        from weasyprint import HTML
        HTML(string=print_html, base_url=str(HERE)).write_pdf(
            str(HERE / "resume.pdf"), pdf_variant="pdf/ua-1")
        made.append("resume.pdf")
    except ImportError:
        pass
    print("Generated " + ", ".join(made))


if __name__ == "__main__":
    main()
