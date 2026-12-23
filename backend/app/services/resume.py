"""Resume intelligence: extraction, structured parsing, quality analysis
and job-description comparison. Deterministic local engine only — strict
zero-cost architecture, no external AI calls. Resume text is untrusted."""

import io
import re

from app.services.seed_data import ALIAS_TO_SKILL
from app.services.semantic import SemanticMatcher, find_synonym_skills, mention_context

SECTION_HEADERS = {
    "education": ["education", "academic background", "qualifications"],
    "experience": ["experience", "work experience", "professional experience", "employment"],
    "internships": ["internships", "internship experience"],
    "projects": ["projects", "personal projects", "academic projects"],
    "skills": ["skills", "technical skills", "core competencies", "technologies"],
    "certifications": ["certifications", "certificates", "courses"],
    "achievements": ["achievements", "awards", "honours", "honors", "accomplishments"],
    "summary": ["summary", "profile", "objective", "about"],
}

ACTION_VERBS = {
    "built",
    "developed",
    "designed",
    "implemented",
    "led",
    "created",
    "improved",
    "reduced",
    "increased",
    "automated",
    "deployed",
    "optimised",
    "optimized",
    "analysed",
    "analyzed",
    "delivered",
}


MAX_PDF_PAGES = 30
MAX_DOCX_UNCOMPRESSED = 50 * 1024 * 1024
MAX_DOCX_ENTRIES = 200
# A small compressed file can expand to megabytes of text; parsing/skill
# regexes over unbounded text is a CPU/memory DoS. ~200k chars is far
# beyond any real resume, so extracted text is truncated to this cap
# before it is stored or parsed.
MAX_EXTRACTED_TEXT_CHARS = 200_000


def extract_pdf(data: bytes) -> tuple[str, int]:
    import pymupdf

    doc = pymupdf.open(stream=data, filetype="pdf")
    if len(doc) > MAX_PDF_PAGES:
        raise ValueError(f"PDF has more than {MAX_PDF_PAGES} pages")
    pages = []
    total = 0
    for i, page in enumerate(doc):
        chunk = f"\n[Page {i + 1}]\n" + page.get_text()
        pages.append(chunk[: MAX_EXTRACTED_TEXT_CHARS - total])
        total += len(chunk)
        if total >= MAX_EXTRACTED_TEXT_CHARS:
            break
    return "".join(pages).strip()[:MAX_EXTRACTED_TEXT_CHARS], len(doc)


def extract_docx(data: bytes) -> tuple[str, int]:
    import zipfile

    import docx

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        infos = archive.infolist()
        if len(infos) > MAX_DOCX_ENTRIES:
            raise ValueError("DOCX contains too many entries")
        if sum(info.file_size for info in infos) > MAX_DOCX_UNCOMPRESSED:
            raise ValueError("DOCX uncompressed size exceeds the safety limit")
    document = docx.Document(io.BytesIO(data))
    lines: list[str] = []
    total = 0
    texts = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            texts.append(" | ".join(cell.text for cell in row.cells))
    for text in texts:
        lines.append(text[: MAX_EXTRACTED_TEXT_CHARS - total])
        total += len(text) + 1
        if total >= MAX_EXTRACTED_TEXT_CHARS:
            break
    return "\n".join(lines).strip()[:MAX_EXTRACTED_TEXT_CHARS], 1


def split_sections(text: str) -> dict[str, str]:
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    header_lookup = {alias: name for name, aliases in SECTION_HEADERS.items() for alias in aliases}
    for line in text.splitlines():
        cleaned = line.strip().strip(":").lower()
        if cleaned in header_lookup and len(line.strip()) < 60:
            current = header_lookup[cleaned]
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return {name: "\n".join(lines).strip() for name, lines in sections.items() if "\n".join(lines).strip()}


def find_skills(text: str, exclude_non_evidence: bool = True) -> list[dict]:
    """Alias-aware skill detection with source evidence snippets.

    With ``exclude_non_evidence`` (resume parsing), mentions that are only
    negated ("No experience with Python"), aspirational ("Interested in
    learning Kubernetes") or learning-in-progress ("Currently learning
    SQL") are not counted as evidenced skills. Job-description and topic
    tagging pass False: there a named skill is a requirement/topic, not a
    claim of experience.
    """
    lowered = text.lower()
    found: dict[str, dict] = {}
    for alias, canonical in sorted(ALIAS_TO_SKILL.items(), key=lambda kv: -len(kv[0])):
        if canonical in found:
            continue
        pattern = r"(?<![a-z0-9+#.])" + re.escape(alias) + r"(?![a-z0-9+#])"
        for match in re.finditer(pattern, lowered):
            if exclude_non_evidence and mention_context(text, match.start(), match.end()) != "positive":
                continue
            start = max(0, match.start() - 60)
            snippet = text[start : match.end() + 60].replace("\n", " ").strip()
            found[canonical] = {
                "skill": canonical,
                "matched_as": alias,
                "confidence": 0.9 if alias == canonical.lower() else 0.75,
                "evidence_snippet": snippet,
                "evidence_type": "RESUME_MENTIONED",
            }
            break
    return sorted(found.values(), key=lambda s: s["skill"])


def find_non_evidenced_skills(text: str) -> list[dict]:
    """Skills named only in negated/aspirational/learning statements."""
    evidenced = {s["skill"] for s in find_skills(text)}
    lowered = text.lower()
    excluded: dict[str, dict] = {}
    for alias, canonical in sorted(ALIAS_TO_SKILL.items(), key=lambda kv: -len(kv[0])):
        if canonical in evidenced or canonical in excluded:
            continue
        pattern = r"(?<![a-z0-9+#.])" + re.escape(alias) + r"(?![a-z0-9+#])"
        for match in re.finditer(pattern, lowered):
            context = mention_context(text, match.start(), match.end())
            if context != "positive":
                excluded[canonical] = {"skill": canonical, "context": context}
                break
    return sorted(excluded.values(), key=lambda s: s["skill"])


def parse_resume(text: str) -> dict:
    text = text[:MAX_EXTRACTED_TEXT_CHARS]
    sections = split_sections(text)
    emails = re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", text)
    phones = re.findall(r"\+?\d[\d\s\-()]{8,}\d", text)
    links = re.findall(r"https?://[^\s)]+", text)
    years = re.findall(r"\b(20\d{2})\b", sections.get("education", ""))
    parsed = {
        "email": emails[0] if emails else None,
        "phone": phones[0].strip() if phones else None,
        "links": links[:10],
        "sections_present": sorted(sections.keys()),
        "education": sections.get("education", "")[:2000],
        "graduation_years_mentioned": sorted(set(years)),
        "experience": sections.get("experience", "")[:3000],
        "internships": sections.get("internships", "")[:2000],
        "projects": sections.get("projects", "")[:3000],
        "certifications": sections.get("certifications", "")[:1500],
        "achievements": sections.get("achievements", "")[:1500],
        "summary": sections.get("summary", "")[:1000],
        "skills": find_skills(text),
        "skills_not_evidenced": find_non_evidenced_skills(text),
        "parser": "local-deterministic",
    }
    return parsed


def analyse_resume(text: str, parsed: dict) -> dict:
    text = text[:MAX_EXTRACTED_TEXT_CHARS]
    sections = set(parsed["sections_present"])
    words = len(text.split())
    bullets = [ln.strip() for ln in text.splitlines() if ln.strip().startswith(("•", "-", "*", "–"))]
    quantified = [b for b in bullets if re.search(r"\d+(\.\d+)?\s*(%|x|users|ms|seconds|hours)?", b)]
    strong_bullets = [
        b for b in bullets if b.lstrip("•-*– ").split(" ")[0].lower().strip(",") in ACTION_VERBS
    ]
    checks = []

    def check(name: str, passed: bool, detail: str, suggestion: str) -> None:
        checks.append({"check": name, "passed": passed, "detail": detail, "suggestion": suggestion})

    check(
        "Contact email present",
        bool(parsed["email"]),
        parsed["email"] or "No email found",
        "Add a professional email address to the header.",
    )
    check(
        "Education section",
        "education" in sections,
        "Found" if "education" in sections else "Missing",
        "Add an Education section with degree, institution and graduation year.",
    )
    check(
        "Skills section",
        "skills" in sections or len(parsed["skills"]) >= 5,
        f"{len(parsed['skills'])} recognised skills mentioned",
        "Add a Technical Skills section grouped by category.",
    )
    check(
        "Projects section",
        "projects" in sections,
        "Found" if "projects" in sections else "Missing",
        "Add 2-3 projects with problem, technologies and outcome.",
    )
    check(
        "Experience or internships",
        bool(sections & {"experience", "internships"}),
        "Found" if sections & {"experience", "internships"} else "Missing",
        "Add internships, freelance or open-source experience if you have any; do not invent it.",
    )
    check(
        "Quantified achievements",
        len(quantified) >= 2,
        f"{len(quantified)} bullet(s) contain numbers/metrics",
        "Quantify impact where truthful (users, latency, accuracy, time saved).",
    )
    check(
        "Action-verb bullet points",
        len(strong_bullets) >= 3,
        f"{len(strong_bullets)} bullet(s) start with strong action verbs",
        "Start bullets with verbs like Built, Designed, Automated, Improved.",
    )
    check(
        "Readable length",
        250 <= words <= 1100,
        f"{words} words extracted",
        "Aim for a focused one-to-two page resume (roughly 400-900 words).",
    )
    check(
        "Professional links",
        bool(parsed["links"]),
        f"{len(parsed['links'])} link(s) found",
        "Add GitHub/LinkedIn/portfolio links that show your work.",
    )

    passed = sum(1 for c in checks if c["passed"])
    score = round(100 * passed / len(checks))
    weak_projects = []
    if "projects" in sections and len(parsed["projects"].split()) < 40:
        weak_projects.append(
            "Project descriptions are very brief; add problem, stack and outcome per project."
        )
    vague = [
        b
        for b in bullets
        if any(w in b.lower() for w in ("responsible for", "worked on", "helped with", "various", "etc"))
    ]
    return {
        "quality_score": score,
        "score_meaning": "Share of transparent completeness/readability checks passed. "
        "It is not a hiring probability.",
        "checks": checks,
        "strengths": [c["check"] for c in checks if c["passed"]],
        "improvements": [c["suggestion"] for c in checks if not c["passed"]],
        "weak_project_descriptions": weak_projects,
        "vague_statements": vague[:5],
        "word_count": words,
        "skills_mentioned": [s["skill"] for s in parsed["skills"]],
        "note": "Skills above are resume-mentioned evidence only; assessments verify proficiency.",
    }


def parse_job_description(text: str, title_hint: str = "") -> dict:
    skills = find_skills(text, exclude_non_evidence=False)
    lowered = text.lower()
    preferred_markers = ("preferred", "nice to have", "bonus", "plus")
    required, preferred = [], []
    sentences = re.split(r"[.\n;]", lowered)
    for skill in skills:
        sentence = next((s for s in sentences if skill["matched_as"] in s), "")
        marker_positions = [sentence.find(m) for m in preferred_markers if m in sentence]
        skill_position = sentence.find(skill["matched_as"])
        is_preferred = bool(marker_positions) and min(marker_positions) < skill_position
        (preferred if is_preferred else required).append(skill["skill"])
    for skill, phrase in find_synonym_skills(text).items():
        if skill not in required and skill not in preferred:
            sentence = next((s for s in sentences if phrase in s), "")
            marker_positions = [sentence.find(m) for m in preferred_markers if m in sentence]
            is_preferred = bool(marker_positions) and min(marker_positions) < sentence.find(phrase)
            (preferred if is_preferred else required).append(skill)
    experience = re.findall(r"(\d+)\+?\s*(?:years|yrs)", lowered)
    education = [kw for kw in ("bachelor", "master", "b.tech", "m.tech", "phd", "degree") if kw in lowered]
    return {
        "title": title_hint or (text.strip().splitlines()[0][:120] if text.strip() else ""),
        "required_skills": sorted(set(required)),
        "preferred_skills": sorted(set(preferred) - set(required)),
        "experience_years_mentioned": sorted({int(e) for e in experience}),
        "education_keywords": education,
        "responsibilities_excerpt": text.strip()[:1500],
    }


def compare_resume_to_job(parsed: dict, analysis: dict, job: dict) -> dict:
    resume_skills = {s["skill"] for s in parsed["skills"]}
    required = set(job["required_skills"])
    preferred = set(job["preferred_skills"])
    matched_required = sorted(required & resume_skills)
    missing_required = sorted(required - resume_skills)
    matched_preferred = sorted(preferred & resume_skills)
    coverage = round(100 * len(matched_required) / len(required)) if required else 100
    preferred_coverage = round(100 * len(matched_preferred) / len(preferred)) if preferred else 100
    suggestions = []
    for skill in missing_required:
        suggestions.append(
            f"{skill} is required but not evidenced in your resume. If you know it, add a "
            f"project/bullet showing it; otherwise learn it and verify with an assessment."
        )
    if job["education_keywords"] and not parsed["education"]:
        suggestions.append(
            "The job mentions education requirements but your resume has no clear Education section."
        )
    try:
        semantic = SemanticMatcher().match_requirements(parsed, sorted(required), sorted(preferred))
    except Exception:  # semantic layer must never break deterministic compare
        semantic = {
            "engine": "local-deterministic-fallback",
            "semantic_required_coverage_percent": coverage,
            "semantic_preferred_coverage_percent": preferred_coverage,
            "match_explanations": [],
            "semantic_note": "Semantic matching unavailable; exact deterministic "
            "coverage shown. It is not verified proficiency.",
        }
    return {
        **semantic,
        "required_skill_coverage_percent": coverage,
        "preferred_skill_coverage_percent": preferred_coverage,
        "matched_required_skills": matched_required,
        "missing_required_skills": missing_required,
        "matched_preferred_skills": matched_preferred,
        "missing_preferred_skills": sorted(preferred - resume_skills),
        "education_alignment": (
            "Education section present" if parsed["education"] else "No education section detected"
        ),
        "experience_alignment": (
            "Experience/internship section present"
            if parsed["experience"] or parsed["internships"]
            else "No experience section detected"
        ),
        "suggestions": suggestions,
        "note": "Coverage measures evidenced skill overlap with this job description. "
        "It is not an employment probability and does not verify proficiency.",
    }
