"""Look up sections in the public CUNY class schedule."""

import argparse
import json
import re
import time
from datetime import datetime, timezone
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup
from sqlalchemy.exc import SQLAlchemyError

from .models import ScheduleSection
from .refresh_lock import refresh_lock
from .storage import save_snapshot

SEARCH = "https://globalsearch.cuny.edu/CFGlobalSearchTool/search.jsp"


def select_option(form, name, *, label=None, value=None):
    choices = form_options(form, name)
    for code, caption in choices.items():
        if caption == label or code == value:
            return code, caption
    raise ValueError(f"Choice {label or value!r} unavailable in {name}")


def form_options(form, name):
    # Some forms nest options inside an unclosed blank placeholder.
    return {option["value"]: option.get_text(strip=True)
            for option in form.select(f'select[name="{name}"] option[value]') if option["value"]}


def starting_form(client):
    response = client.get(SEARCH)
    response.raise_for_status()
    form = BeautifulSoup(response.text, "html.parser").select_one('form[name="searchform"]')
    if form is None:
        raise ValueError("CUNY did not return its institution selection form")
    institutions = {}
    for field in form.select('input[name="inst_selection"][value]'):
        label = form.find("label", attrs={"for": field.get("id")})
        if not label:
            raise ValueError("Missing institution label on CUNY form")
        institutions[field["value"]] = label.get_text(strip=True)
    if not institutions or not form_options(form, "term_value") or not form.get("action"):
        raise ValueError("Incomplete institution or term selection form")
    return urljoin(str(response.url), form["action"]), form, institutions


def subject_form(client, term, institution):
    url, form, institutions = starting_form(client)
    choice = institution.strip().casefold()
    matches = [(code, name) for code, name in institutions.items()
               if choice in (code.casefold(), name.casefold())]
    if len(matches) != 1:
        raise ValueError(f"Unknown institution {institution!r}. Use --discover to list choices.")
    code, name = matches[0]
    term_code, _ = select_option(form, "term_value", label=term)
    response = client.post(url, data={
        "inst_selection": code, "selectedInstName": f"{name} | ",
        "term_value": term_code, "selectedTermName": term, "next_btn": "Next",
    })
    response.raise_for_status()
    form = BeautifulSoup(response.text, "html.parser").select_one('form[name="class_search_form"]')
    if form is None or not form.get("action"):
        raise ValueError("CUNY did not return its subject selection form")

    return code, name, urljoin(str(response.url), form["action"]), form


def get_results(client, term, subject, institution, career):
    code, name, url, form = subject_form(client, term, institution)
    # Submit the same blank fields and selected defaults as the browser.
    # Leaving open_class unchecked includes closed sections.
    data = {field["name"]: field.get("value", "") for field in
            form.select('input[type="hidden"][name], input[type="text"][name]')}
    for field in form.select("select[name]"):
        default = field.select_one("option[selected]") or field.select_one("option")
        data[field["name"]] = default.get("value", "") if default else ""
    data["subject_name"], data["selectedSubjectName"] = select_option(form, "subject_name", value=subject)
    data["courseCareer"], data["selectedCCareerName"] = select_option(form, "courseCareer", label=career)
    for field, hidden in [("meetingStart", "selectedMeetingStartName"), ("meetingEnd", "selectedMeetingEndName"),
                          ("daysOfWeek", "selectedDaysOfWeekName"), ("instructor", "selectedInstructorName")]:
        _, data[hidden] = select_option(form, field, value=data.get(field))
    data["search_btn_search"] = "Search"
    response = client.post(url, data=data)
    response.raise_for_status()
    return code, name, data["selectedSubjectName"], response.text


def parse_sections(html: str, term: str, subject: str, institution: str, name: str, career: str,
                   subject_label: str | None = None) -> list[ScheduleSection]:
    page = BeautifulSoup(html, "html.parser")
    error = page.select_one(".display-error")
    if error and error.get_text(strip=True) == "The search returns no results that match the criteria specified.":
        scope = page.select_one(".shadowbox p")
        selected = page.select_one('select[name="subject_name"] option[selected]')
        level = page.select_one('select[name="courseCareer"] option[selected]')
        if (scope and scope.get_text(strip=True) == f"{name} | {term}"
                and selected and selected.get("value") == subject
                and level and level.get_text(strip=True) == career and not page.select_one("table.classinfo")):
            return []
        raise ValueError("No-results response does not match the requested search")

    criteria = page.select("form[name=form_search] .testing_msg:first-of-type strong")
    # CUNY can display a different subject prefix in its headings from the search code.
    confirmed = subject_label is not None and [tag.get_text(strip=True) for tag in criteria[:2]] == [subject_label, career]
    if criteria and subject_label is not None and not confirmed:
        raise ValueError("Unexpected subject or career in the search criteria")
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
        if heading is None:
            raise ValueError("Missing course heading")
        title = " ".join(heading.get_text(" ", strip=True).split())
        course = re.fullmatch(r"(\S+?)\.?\s+(\S+)\s+-\s+(.+)", title)
        if not course or (course[1] != subject and not confirmed):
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
            status_icon = row.select_one('td[data-label="Status"] img')
            status = None
            if status_icon:
                status = (status_icon.get("aria-label") or status_icon.get("alt") or "").strip() or None
            sections.append(ScheduleSection(
                institution=institution,
                institution_name=name,
                career=career,
                term=term,
                subject=subject,
                catalog_number=course[2],
                title=course[3],
                class_number=number,
                section=section,
                days_and_times=meetings,
                mode=mode,
                status=status,
            ))
    if len(sections) != int(count[1]) or len({s.class_number for s in sections}) != len(sections):
        raise ValueError(f"Incomplete or duplicate results: expected {count[1]} sections, read {len(sections)}")
    return sections


def lookup(client, term, subject, institution, career, save):
    code, name, subject_label, html = get_results(client, term, subject, institution, career)
    sections = parse_sections(html, term, subject, code, name, career, subject_label)
    if save:
        save_snapshot(code, term, subject, career, sections)
    return sections


def run(client, args):
    if args.discover and not args.term:
        _, form, institutions = starting_form(client)
        return {"institutions": institutions, "terms": form_options(form, "term_value")}

    if args.subject:
        rows = lookup(client, args.term, args.subject.strip().upper(), args.institution, args.career, args.save)
        return [row.model_dump() for row in rows]

    code, name, _, form = subject_form(client, args.term, args.institution)
    subjects = form_options(form, "subject_name")
    careers = form_options(form, "courseCareer")
    if not subjects or not careers:
        raise ValueError("Missing subject or career choices on the CUNY search form")
    report = {"institution": code, "institution_name": name, "term": args.term}
    if args.discover:
        return {**report, "subjects": subjects, "careers": careers}

    select_option(form, "courseCareer", label=args.career)
    report["career"] = args.career
    with refresh_lock(code, args.term) as acquired:
        if not acquired:
            return {**report, "status": "skipped_overlap", "results": []}
        results = import_subjects(client, subjects, code, args.term, args.career)
    return {**report, "results": results}


def import_subjects(client, subjects, code, term, career):
    results = []
    for subject in subjects:
        time.sleep(1)
        try:
            rows = lookup(client, term, subject, code, career, save=True)
            results.append({"subject": subject, "status": "imported" if rows else "empty",
                            "section_count": len(rows)})
        except (httpx.HTTPError, ValueError, SQLAlchemyError) as exc:
            results.append({"subject": subject, "status": "failed", "error": str(exc)})
    return results


def refresh(client, args):
    started = datetime.now(timezone.utc)
    try:
        report = run(client, args)
    except (httpx.HTTPError, ValueError, SQLAlchemyError, OSError) as exc:
        report = {"institution": args.institution, "term": args.term, "career": args.career,
                  "status": "failed", "error": str(exc), "results": []}

    counts = {"imported": 0, "empty": 0, "failed": 0}
    for result in report["results"]:
        counts[result["status"]] += 1
    if "status" not in report:
        if counts["failed"] == 0:
            report["status"] = "success"
        elif counts["imported"] or counts["empty"]:
            report["status"] = "partial_failure"
        else:
            report["status"] = "failed"
    report.update(started_at=started.isoformat(), finished_at=datetime.now(timezone.utc).isoformat(),
                  subject_counts=counts)
    return report


def refresh_cycle(client, args):
    selections = [(args.institution, args.term, args.career), *args.also_refresh]
    exit_code = 0
    for institution, term, career in selections:
        selection = argparse.Namespace(institution=institution, term=term, career=career,
                                      subject=None, discover=False)
        report = refresh(client, selection)
        print(json.dumps(report, ensure_ascii=False), flush=True)
        if report["status"] in {"failed", "partial_failure"}:
            exit_code = 1
    return exit_code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--institution", default="BKL01", help="CUNY institution code or full name")
    parser.add_argument("--career", default="Undergraduate", help="Displayed academic career")
    parser.add_argument("--save", action="store_true", help="Publish a single subject lookup")
    parser.add_argument("--term", help='Displayed term label, e.g. "2026 Fall Term"')
    parser.add_argument("--also-refresh", action="append", nargs=3, default=[],
                        metavar=("INSTITUTION", "TERM", "CAREER"),
                        help="Refresh this additional selection after the primary one (repeatable)")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--subject", help="Subject code, e.g. PHIL")
    mode.add_argument("--discover", action="store_true", help="List institutions and terms, or subjects and careers with --term")
    mode.add_argument("--all-subjects", "--refresh", action="store_true",
                      help="Import all subjects for each selected institution, term and career")
    args = parser.parse_args()
    if not args.discover and not args.term:
        parser.error("--term is required for schedule lookups")
    if args.discover and args.save:
        parser.error("--discover does not accept --save")
    if args.also_refresh and not args.all_subjects:
        parser.error("--also-refresh requires --refresh or --all-subjects")
    try:
        with httpx.Client(follow_redirects=True, timeout=45) as client:
            if args.all_subjects:
                exit_code = refresh_cycle(client, args)
                if exit_code:
                    parser.exit(exit_code)
                return
            output = run(client, args)
    except (httpx.HTTPError, ValueError, SQLAlchemyError) as exc:
        parser.exit(1, f"Schedule lookup failed: {exc}\n")
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
