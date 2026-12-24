"""Seeds and queries the skill/career/project catalogues; evidence + gap engine."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.platform import (
    AssessmentQuestion,
    CareerRole,
    EvidenceType,
    Project,
    RoleSkillRequirement,
    Skill,
    SkillCategory,
    StudentSkill,
)
from app.services.seed_data import (
    ALL_SKILLS,
    CAREER_ROLES,
    CODING_TESTS,
    PROJECTS,
    QUESTIONS,
    SQL_FIXTURES,
    TAXONOMY,
)

EVIDENCE_CONFIDENCE = {
    EvidenceType.self_reported: 0.3,
    EvidenceType.resume_mentioned: 0.45,
    EvidenceType.project_evidenced: 0.65,
    EvidenceType.interview_evidenced: 0.7,
    EvidenceType.assessment_verified: 0.95,
}


def ensure_catalogue(db: Session) -> None:
    """Idempotently seed taxonomy, roles, questions and projects."""
    if db.scalar(select(SkillCategory.id).limit(1)):
        return
    categories: dict[str, SkillCategory] = {}
    skills: dict[str, Skill] = {}
    for category_name, entries in TAXONOMY.items():
        category = SkillCategory(name=category_name)
        db.add(category)
        db.flush()
        categories[category_name] = category
        for name, aliases, title, url in entries:
            skill = Skill(
                category_id=category.id, name=name, aliases=aliases, resource_title=title, resource_url=url
            )
            db.add(skill)
            skills[name] = skill
    db.flush()
    for role_name, (description, requirements, fundamentals) in CAREER_ROLES.items():
        role = CareerRole(
            name=role_name,
            description=description,
            fundamentals=fundamentals,
            assessment_topics=sorted({r[0] for r in requirements}),
        )
        db.add(role)
        db.flush()
        for skill_name, required, preferred, weight in requirements:
            db.add(
                RoleSkillRequirement(
                    career_role_id=role.id,
                    skill_id=skills[skill_name].id,
                    required_proficiency=required,
                    is_preferred=preferred,
                    weight=weight,
                )
            )
    for category, skill_name, qtype, difficulty, prompt, options, correct, explanation in QUESTIONS:
        test_cases: list = []
        if qtype == "coding":
            for prefix, tests in CODING_TESTS.items():
                if prompt.startswith(prefix):
                    test_cases = tests
        if qtype == "sql":
            for key, fixture in SQL_FIXTURES.items():
                if key in prompt:
                    test_cases = [fixture]
        db.add(
            AssessmentQuestion(
                category=category,
                skill_name=skill_name,
                question_type=qtype,
                difficulty=difficulty,
                prompt=prompt,
                options=options,
                correct_answer=correct,
                explanation=explanation,
                test_cases=test_cases,
            )
        )
    for project in PROJECTS:
        db.add(Project(**project))
    db.commit()


def skill_by_name(db: Session, name: str) -> Skill | None:
    return db.scalar(select(Skill).where(Skill.name == name))


def record_evidence(
    db: Session,
    user_id: uuid.UUID,
    skill_name: str,
    evidence_type: EvidenceType,
    proficiency: float,
    source_ref: str | None = None,
    evidence: dict | None = None,
    confidence: float | None = None,
) -> StudentSkill | None:
    """Upsert one evidence record.

    Provenance rule: source/evidence/confidence are only overwritten when
    the new proficiency improves on the stored one, or equals it (newer
    signal). A weaker later signal never replaces the provenance of the
    stronger evidence it failed to beat."""
    ensure_catalogue(db)
    skill = skill_by_name(db, skill_name)
    if not skill:
        return None
    proficiency = max(0.0, min(10.0, proficiency))
    row = db.scalar(
        select(StudentSkill).where(
            StudentSkill.user_id == user_id,
            StudentSkill.skill_id == skill.id,
            StudentSkill.evidence_type == evidence_type,
        )
    )
    if row is None:
        row = StudentSkill(
            user_id=user_id,
            skill_id=skill.id,
            evidence_type=evidence_type,
            proficiency=proficiency,
            confidence=confidence or EVIDENCE_CONFIDENCE[evidence_type],
            source_ref=source_ref,
            evidence=evidence or {},
        )
        db.add(row)
    elif proficiency >= row.proficiency:
        row.proficiency = proficiency
        row.confidence = confidence or EVIDENCE_CONFIDENCE[evidence_type]
        row.source_ref = source_ref or row.source_ref
        row.evidence = evidence or row.evidence
    # else: weaker signal; keep stored proficiency and its provenance.
    db.flush()
    return row


def student_evidence(db: Session, user_id: uuid.UUID) -> dict[str, dict]:
    rows = db.execute(
        select(StudentSkill, Skill)
        .join(Skill, Skill.id == StudentSkill.skill_id)
        .where(StudentSkill.user_id == user_id)
    ).all()
    result: dict[str, dict] = {}
    for record, skill in rows:
        entry = result.setdefault(
            skill.name, {"skill": skill.name, "category": None, "evidence": [], "verified_proficiency": None}
        )
        entry["evidence"].append(
            {
                "type": record.evidence_type.value,
                "proficiency": record.proficiency,
                "confidence": record.confidence,
                "source_ref": record.source_ref,
                "updated_at": record.updated_at.isoformat() if record.updated_at else None,
            }
        )
        if record.evidence_type == EvidenceType.assessment_verified:
            entry["verified_proficiency"] = record.proficiency
            entry["verified_confidence"] = record.confidence
    # attach categories
    for name, entry in result.items():
        entry["category"] = ALL_SKILLS.get(name, {}).get("category")
    return result


def student_evidence_bulk(db: Session, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict]:
    """Evidence for many students in one query (analytics path)."""
    result: dict[uuid.UUID, dict] = {uid: {} for uid in user_ids}
    if not user_ids:
        return result
    rows = db.execute(
        select(StudentSkill, Skill)
        .join(Skill, Skill.id == StudentSkill.skill_id)
        .where(StudentSkill.user_id.in_(user_ids))
    ).all()
    for record, skill in rows:
        entry = result[record.user_id].setdefault(
            skill.name, {"skill": skill.name, "category": None, "evidence": [], "verified_proficiency": None}
        )
        entry["evidence"].append(
            {
                "type": record.evidence_type.value,
                "proficiency": record.proficiency,
                "confidence": record.confidence,
                "source_ref": record.source_ref,
                "updated_at": record.updated_at.isoformat() if record.updated_at else None,
            }
        )
        if record.evidence_type == EvidenceType.assessment_verified:
            entry["verified_proficiency"] = record.proficiency
            entry["verified_confidence"] = record.confidence
    for per_user in result.values():
        for name, entry in per_user.items():
            entry["category"] = ALL_SKILLS.get(name, {}).get("category")
    return result


def skill_gap_report(
    db: Session, user_id: uuid.UUID, role_name: str, evidence: dict | None = None
) -> dict | None:
    """Deterministic, explainable gap analysis.

    Gap = max(0, Required - Verified). Only ASSESSMENT_VERIFIED proficiency
    counts as verified; unverified skills are reported as 'not yet verified'
    with their weaker evidence shown separately — never silently scored.
    """
    ensure_catalogue(db)
    role = db.scalar(select(CareerRole).where(CareerRole.name == role_name))
    if not role:
        return None
    if evidence is None:
        evidence = student_evidence(db, user_id)
    requirements = db.execute(
        select(RoleSkillRequirement, Skill)
        .join(Skill, Skill.id == RoleSkillRequirement.skill_id)
        .where(RoleSkillRequirement.career_role_id == role.id)
    ).all()
    # Only cite an assessment that actually exists in the bank: many
    # taxonomy skills have no questions yet, and telling a student to
    # "take a {skill} assessment" for those is a dead end (QA 2026-12-24).
    assessable_skills = set(db.scalars(select(AssessmentQuestion.skill_name).distinct()))
    items = []
    weighted_gap = 0.0
    weighted_required = 0.0
    verified_count = 0
    for req, skill in requirements:
        entry = evidence.get(skill.name, {})
        verified = entry.get("verified_proficiency")
        gap = round(max(0.0, req.required_proficiency - (verified or 0.0)), 2)
        priority_score = round(gap * req.weight * (0.6 if req.is_preferred else 1.0), 2)
        if verified is not None:
            verified_count += 1
        weighted_gap += priority_score
        weighted_required += req.required_proficiency * req.weight * (0.6 if req.is_preferred else 1.0)
        assessment_available = skill.name in assessable_skills
        if verified is None:
            if assessment_available:
                explanation = (
                    f"No assessment evidence yet for {skill.name}; take a "
                    f"{skill.name} assessment to verify proficiency against the "
                    f"required {req.required_proficiency:g}/10."
                )
            else:
                explanation = (
                    f"No assessment evidence yet for {skill.name}, and no "
                    f"{skill.name} assessment is currently available on "
                    f"SkillBridge, so it cannot be assessment-verified yet "
                    f"(required {req.required_proficiency:g}/10). Study it via "
                    f"the linked resource; resume/project evidence stays "
                    f"unverified until an assessment exists."
                )
            status = "not_verified"
        elif gap == 0:
            explanation = f"Verified {verified:g}/10 meets the required {req.required_proficiency:g}/10."
            status = "met"
        else:
            explanation = (
                f"Verified {verified:g}/10 is {gap:g} below the required "
                f"{req.required_proficiency:g}/10 for {role.name}."
            )
            status = "gap"
        items.append(
            {
                "skill": skill.name,
                "category": ALL_SKILLS.get(skill.name, {}).get("category"),
                "required_proficiency": req.required_proficiency,
                "verified_proficiency": verified,
                "gap": gap,
                "status": status,
                "is_preferred": req.is_preferred,
                "weight": req.weight,
                "priority_score": priority_score,
                "confidence": entry.get("verified_confidence"),
                "assessment_available": assessment_available,
                "evidence": entry.get("evidence", []),
                "explanation": explanation,
                "resource_title": skill.resource_title,
                "resource_url": skill.resource_url,
            }
        )
    items.sort(key=lambda i: -i["priority_score"])
    coverage = round(100 * (1 - weighted_gap / weighted_required), 1) if weighted_required else 0.0
    return {
        "career_role": role.name,
        "formula": "Gap = max(0, Required Proficiency - Verified Proficiency); "
        "only assessment-verified proficiency counts as verified.",
        "verified_skill_count": verified_count,
        "total_skill_count": len(items),
        "weighted_coverage_percent": coverage,
        "readiness_note": "Coverage is a preparation indicator based on verified evidence, "
        "not a prediction or guarantee of employment.",
        "strengths": [i for i in items if i["status"] == "met"],
        "priority_gaps": [i for i in items if i["status"] != "met"],
        "items": items,
    }
