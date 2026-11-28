"""Look up sections in the public CUNY class schedule."""

import argparse
import json
import re
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from .models import ScheduleSection
from .storage import save_snapshot

SEARCH = "https://globalsearch.cuny.edu/CFGlobalSearchTool/search.jsp"


def select_option(form, name, *, label=None, value=None):
    options = form.select(f'select[name="{name}"] option')
    for option in options:
        # CUNY nests some options inside a blank placeholder.
        caption = option.get_text(strip=True)
        code = option.get("value", "")
        if code and (caption == label or code == value):
            return code, caption
    raise ValueError(f"Choice {label or value!r} unavailable in {name}")


def get_results(client, term, subject, institution, career):
    response = client.get(SEARCH)
    response.raise_for_status()
    form = BeautifulSoup(response.text, "html.parser").select_one('form[name="searchform"]')
    if form is None:
        raise ValueError("CUNY did not return its institution selection form")
    college = form.find("input", attrs={"name": "inst_selection", "value": institution})
    if college is None:
        choices = ", ".join(field["value"] for field in form.select('input[name="inst_selection"]'))
        raise ValueError(f"Unknown institution {institution!r}. Available codes: {choices}")
    name = form.find("label", attrs={"for": college["id"]}).get_text(strip=True)
    term_code, _ = select_option(form, "term_value", label=term)
    url = urljoin(str(response.url), form["action"])
    response = client.post(url, data={
        "inst_selection": college["value"], "selectedInstName": f"{name} | ",
        "term_value": term_code, "selectedTermName": term, "next_btn": "Next",
    })
    response.raise_for_status()
    form = BeautifulSoup(response.text, "html.parser").select_one('form[name="class_search_form"]')
    if form is None:
        raise ValueError("CUNY did not return its subject selection form")

    # Submit the same blank fields and selected defaults as the browser.
    # Leaving open_class unchecked includes closed sections.
    data = {field["name"]: field.get("value", "") for field in
            form.select('input[type="hidden"][name], input[type="text"][name]')}
    for field in form.select("select[name]"):
        default = field.select_one("option[selected]") or field.select_one("option")
        data[field["name"]] = default.get("value", "")
    data["subject_name"], data["selectedSubjectName"] = select_option(form, "subject_name", value=subject)
    data["courseCareer"], data["selectedCCareerName"] = select_option(form, "courseCareer", label=career)
    for field, hidden in [("meetingStart", "selectedMeetingStartName"), ("meetingEnd", "selectedMeetingEndName"),
                          ("daysOfWeek", "selectedDaysOfWeekName"), ("instructor", "selectedInstructorName")]:
        _, data[hidden] = select_option(form, field, value=data[field])
    data["search_btn_search"] = "Search"
    response = client.post(urljoin(str(response.url), form["action"]), data=data)
    response.raise_for_status()
    return name, response.text


def parse_sections(html: str, term: str, subject: str, institution: str, name: str, career: str) -> list[ScheduleSection]:
    page = BeautifulSoup(html, "html.parser")
    institution_link = page.select_one("#imageDivLink_inst0")
    header = institution_link.find_parent(class_="testing_msg") if institution_link else None
    summary = " ".join(header.stripped_strings) if header else ""
    pattern = rf"{re.escape(name)}\s*\|\s*{re.escape(term)}\s*\|\s*(\d+) class section\(s\) found"
    count = re.fullmatch(pattern, summary.strip())
    if not count:
        raise ValueError("CUNY did not return the expected institution and term results summary")

    sections = []
    for table in page.select("table.classinfo"):
        heading = table.find_previous(class_="testing_msg")
        title = " ".join(heading.get_text(" ", strip=True).split())
        course = re.fullmatch(rf"{re.escape(subject)}\.?\s+(\S+)\s+-\s+(.+)", title)
        if not course:
            raise ValueError(f"Unexpected course heading: {title!r}")
        for row in table.select("tr"):
            cells = {cell.get("data-label"): cell for cell in row.find_all("td", recursive=False)}
            if not cells:
                continue
            try:
                number = cells["Class"].get_text(strip=True)
                section = cells["Section"].get_text(" ", strip=True)
                meetings = list(cells["DaysAndTimes"].stripped_strings)
                mode = cells["Instruction Mode"].get_text(" ", strip=True)
            except KeyError as exc:
                raise ValueError(f"Missing schedule column: {exc}") from exc
            sections.append(ScheduleSection(
                institution=institution,
                institution_name=name,
                career=career,
                term=term,
                subject=subject,
                catalog_number=course[1],
                title=course[2],
                class_number=number,
                section=section,
                days_and_times=meetings,
                mode=mode,
            ))
    if len(sections) != int(count[1]) or len({s.class_number for s in sections}) != len(sections):
        raise ValueError(f"Incomplete or duplicate results: expected {count[1]} sections, read {len(sections)}")
    return sections


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--institution", default="BKL01", type=str.upper, help="CUNY institution code")
    parser.add_argument("--career", default="Undergraduate", help="Displayed academic career")
    parser.add_argument("--save", action="store_true", help="Publish the validated result to the database")
    parser.add_argument("--term", required=True, help='Displayed term label, e.g. "2026 Fall Term"')
    parser.add_argument("--subject", required=True, help="Subject code, e.g. PHIL")
    args = parser.parse_args()
    subject = args.subject.strip().upper()
    try:
        with httpx.Client(follow_redirects=True, timeout=45) as client:
            name, html = get_results(client, args.term, subject, args.institution, args.career)
        sections = parse_sections(html, args.term, subject, args.institution, name, args.career)
        if args.save:
            save_snapshot(args.institution, args.term, subject, args.career, sections)
    except (httpx.HTTPError, ValueError) as exc:
        parser.exit(1, f"Schedule lookup failed: {exc}\n")
    print(json.dumps([section.model_dump() for section in sections], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
