import hashlib
import logging
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.permissions import ai_rate_limit, require_roles, resume_rate_limit
from app.db.session import get_db
from app.models.entities import Role, User
from app.models.platform import EvidenceType, JobDescription, Resume, ResumeComparison, Skill, StudentSkill
from app.schemas.platform import CompareIn, JobDescriptionIn
from app.services import core as svc
from app.services.antivirus import InfectedFileError, enforce_scan
from app.services.catalogue import ensure_catalogue, record_evidence
from app.services.resume import (
    MAX_EXTRACTED_TEXT_CHARS,
    analyse_resume,
    compare_resume_to_job,
    extract_docx,
    extract_pdf,
    parse_job_description,
    parse_resume,
)
from app.services.storage import delete_private, read_private, save_private

logger = logging.getLogger("skillbridge.resumes")
router = APIRouter(tags=["resumes"])
student_only = require_roles(Role.student)

ALLOWED = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def resume_out(resume: Resume, include_detail: bool = False) -> dict:
    data = {
        "id": str(resume.id),
        "filename": resume.filename,
        "content_type": resume.content_type,
        "size_bytes": resume.size_bytes,
        "status": resume.status,
        "is_active": resume.is_active,
        "error": resume.error,
        "created_at": resume.created_at.isoformat() if resume.created_at else None,
        "processed_at": resume.processed_at.isoformat() if resume.processed_at else None,
        "quality_score": (resume.analysis or {}).get("quality_score"),
        "skills_mentioned": (resume.analysis or {}).get("skills_mentioned", []),
    }
    if include_detail:
        data["extraction"] = resume.extraction or {}
        # Unprocessed resumes (needs_ocr/failed/queued) store an empty dict;
        # expose null so clients never render a partial analysis object.
        analysis = resume.analysis or {}
        data["analysis"] = analysis if isinstance(analysis.get("checks"), list) else None
        data["extracted_text_preview"] = (resume.extracted_text or "")[:4000]
    return data


def _own_resume(db: Session, user: User, resume_id: uuid.UUID) -> Resume:
    resume = db.get(Resume, resume_id)
    if not resume or resume.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resume not found")
    return resume


def _resume_skill_entries(resume: Resume) -> list[dict]:
    """Skill entries extracted from a resume (name/confidence/snippet)."""
    entries = (resume.extraction or {}).get("skills")
    if isinstance(entries, list) and entries:
        return [e for e in entries if isinstance(e, dict) and e.get("skill")]
    mentioned = (resume.analysis or {}).get("skills_mentioned") or []
    return [{"skill": name, "confidence": 0.45} for name in mentioned]


def _revoke_resume_evidence(db: Session, resume: Resume, *, exclude_ids: set) -> None:
    """Revoke RESUME_MENTIONED evidence sourced from ``resume``.

    If another remaining resume also evidences the skill, provenance is
    repointed to that resume; otherwise the evidence row is deleted.
    ``exclude_ids`` are resumes being deleted/deactivated in this operation
    (they no longer count as backing evidence).
    """
    source = f"resume:{resume.id}"
    rows = db.scalars(
        select(StudentSkill).where(
            StudentSkill.user_id == resume.user_id,
            StudentSkill.evidence_type == EvidenceType.resume_mentioned,
            StudentSkill.source_ref == source,
        )
    ).all()
    if not rows:
        return
    others = [
        r
        for r in db.scalars(select(Resume).where(Resume.user_id == resume.user_id))
        if r.id not in exclude_ids
    ]
    for row in rows:
        skill = db.get(Skill, row.skill_id)
        backing = None
        if skill:
            for other in others:
                entry = next(
                    (e for e in _resume_skill_entries(other) if e["skill"] == skill.name),
                    None,
                )
                if entry:
                    backing = (other, entry)
                    break
        if backing:
            other, entry = backing
            row.source_ref = f"resume:{other.id}"
            row.confidence = entry.get("confidence") or row.confidence
            row.evidence = {
                "snippet": entry.get("evidence_snippet", ""),
                "matched_as": entry.get("matched_as", skill.name),
            }
        else:
            db.delete(row)
    db.flush()


def process_resume_by_id(db: Session, resume_id: str) -> str:
    resume = db.get(Resume, uuid.UUID(resume_id))
    if not resume:
        return "missing"
    resume.status = "processing"
    db.commit()
    try:
        data = read_private(resume.storage_key)
        if data is None:
            raise ValueError("Stored file is missing")
        if resume.filename.lower().endswith(".pdf"):
            text, pages = extract_pdf(data)
        else:
            text, pages = extract_docx(data)
        text = text[:MAX_EXTRACTED_TEXT_CHARS]
        if len(text.split()) < 30:
            resume.status = "needs_ocr"
            resume.error = (
                "Very little text could be extracted; this may be a scanned "
                "document. OCR is the planned integration point for such files."
            )
            resume.extracted_text = text
            db.commit()
            return resume.status
        parsed = parse_resume(text)
        parsed["pages"] = pages
        analysis = analyse_resume(text, parsed)
        resume.extracted_text = text
        resume.extraction = parsed
        resume.analysis = analysis
        resume.status = "processed"
        resume.error = None
        resume.processed_at = datetime.now(UTC)
        ensure_catalogue(db)
        for skill in parsed["skills"]:
            record_evidence(
                db,
                resume.user_id,
                skill["skill"],
                EvidenceType.resume_mentioned,
                proficiency=4.0,
                confidence=skill["confidence"],
                source_ref=f"resume:{resume.id}",
                evidence={"snippet": skill["evidence_snippet"], "matched_as": skill["matched_as"]},
            )
        svc.audit(db, resume.user_id, "resume.process", str(resume.id), skills=len(parsed["skills"]))
        db.commit()
        return resume.status
    except Exception as exc:
        db.rollback()
        resume = db.get(Resume, uuid.UUID(resume_id))
        if resume:
            resume.status = "failed"
            resume.error = f"Could not process this document ({type(exc).__name__})."
            db.commit()
        logger.exception("resume processing failed %s", resume_id)
        return "failed"


def _process(db: Session, resume: Resume) -> None:
    """Use Celery when a broker is reachable; otherwise run the same
    function inline so local/dev behaviour is identical."""
    if not get_settings().celery_enabled:
        process_resume_by_id(db, str(resume.id))
        db.refresh(resume)
        return
    try:
        from app.tasks.celery_app import process_resume_task

        process_resume_task.delay(str(resume.id))
        resume.status = "queued"
        db.commit()
    except Exception:
        process_resume_by_id(db, str(resume.id))
        db.refresh(resume)


@router.post("/resumes", status_code=status.HTTP_201_CREATED, dependencies=[Depends(resume_rate_limit)])
async def upload_resume(
    file: UploadFile = File(...), user: User = Depends(student_only), db: Session = Depends(get_db)
):
    filename = file.filename or "resume"
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Only PDF and DOCX resumes are accepted")
    max_bytes = get_settings().max_resume_mb * 1024 * 1024
    chunks: list[bytes] = []
    total = 0
    while chunk := await file.read(1024 * 1024):
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                f"Resume must be under {get_settings().max_resume_mb} MB",
            )
        chunks.append(chunk)
    data = b"".join(chunks)
    if len(data) == 0:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The uploaded file is empty")
    if len(data) > max_bytes:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"Resume must be under {get_settings().max_resume_mb} MB",
        )
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "File content does not match a PDF document"
        )
    if ext == ".docx" and not data.startswith(b"PK"):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "File content does not match a DOCX document"
        )
    try:
        enforce_scan(data)
    except InfectedFileError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    ensure_catalogue(db)
    key = save_private(user.id, filename, data)
    has_active = db.scalar(select(Resume.id).where(Resume.user_id == user.id, Resume.is_active.is_(True)))
    resume = Resume(
        user_id=user.id,
        filename=filename,
        content_type=ALLOWED[ext],
        size_bytes=len(data),
        storage_key=key,
        sha256=hashlib.sha256(data).hexdigest(),
        status="uploaded",
        is_active=has_active is None,
    )
    db.add(resume)
    db.flush()
    svc.audit(db, user.id, "resume.upload", str(resume.id), size=len(data))
    db.commit()
    db.refresh(resume)
    _process(db, resume)
    db.refresh(resume)
    return resume_out(resume, include_detail=True)


@router.get("/resumes")
def list_resumes(user: User = Depends(student_only), db: Session = Depends(get_db)):
    rows = db.scalars(select(Resume).where(Resume.user_id == user.id).order_by(Resume.created_at.desc()))
    return [resume_out(r) for r in rows]


@router.get("/resumes/{resume_id}")
def get_resume(resume_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    return resume_out(_own_resume(db, user, resume_id), include_detail=True)


@router.get("/resumes/{resume_id}/download")
def download_resume(resume_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    resume = _own_resume(db, user, resume_id)
    data = read_private(resume.storage_key)
    if data is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Stored file is missing")
    svc.audit(db, user.id, "resume.download", str(resume.id))
    db.commit()
    return Response(
        content=data,
        media_type=resume.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{resume.filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/resumes/{resume_id}/activate")
def activate_resume(resume_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    resume = _own_resume(db, user, resume_id)
    deactivated = []
    for other in db.scalars(select(Resume).where(Resume.user_id == user.id)):
        if other.id != resume.id and other.is_active:
            deactivated.append(other)
        other.is_active = other.id == resume.id
    db.flush()
    # Evidence from a deactivated resume survives only if another resume
    # (including the newly active one) also evidences the skill.
    for other in deactivated:
        _revoke_resume_evidence(db, other, exclude_ids={o.id for o in deactivated})
    for entry in _resume_skill_entries(resume):
        record_evidence(
            db,
            user.id,
            entry["skill"],
            EvidenceType.resume_mentioned,
            proficiency=4.0,
            confidence=entry.get("confidence"),
            source_ref=f"resume:{resume.id}",
            evidence={
                "snippet": entry.get("evidence_snippet", ""),
                "matched_as": entry.get("matched_as", entry["skill"]),
            },
        )
    svc.audit(db, user.id, "resume.activate", str(resume.id))
    db.commit()
    return resume_out(resume)


@router.post("/resumes/{resume_id}/reprocess", dependencies=[Depends(resume_rate_limit)])
def reprocess_resume(resume_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    resume = _own_resume(db, user, resume_id)
    _process(db, resume)
    db.refresh(resume)
    return resume_out(resume, include_detail=True)


@router.delete("/resumes/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resume(resume_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    resume = _own_resume(db, user, resume_id)
    delete_private(resume.storage_key)
    _revoke_resume_evidence(db, resume, exclude_ids={resume.id})
    svc.audit(db, user.id, "resume.delete", str(resume.id))
    db.delete(resume)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------- job descriptions
def jd_out(jd: JobDescription) -> dict:
    return {
        "id": str(jd.id),
        "title": jd.title,
        "company": jd.company,
        "raw_text": jd.raw_text,
        "parsed": jd.parsed,
        "created_at": jd.created_at.isoformat() if jd.created_at else None,
    }


@router.post("/job-descriptions", status_code=status.HTTP_201_CREATED)
def create_jd(payload: JobDescriptionIn, user: User = Depends(student_only), db: Session = Depends(get_db)):
    ensure_catalogue(db)
    jd = JobDescription(
        user_id=user.id,
        title=payload.title,
        company=payload.company,
        raw_text=payload.raw_text,
        parsed=parse_job_description(payload.raw_text, payload.title),
    )
    db.add(jd)
    db.commit()
    db.refresh(jd)
    return jd_out(jd)


@router.get("/job-descriptions")
def list_jds(user: User = Depends(student_only), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(JobDescription)
        .where(JobDescription.user_id == user.id)
        .order_by(JobDescription.created_at.desc())
    )
    return [jd_out(r) for r in rows]


@router.put("/job-descriptions/{jd_id}")
def update_jd(
    jd_id: uuid.UUID,
    payload: JobDescriptionIn,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    jd = db.get(JobDescription, jd_id)
    if not jd or jd.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job description not found")
    jd.title, jd.company, jd.raw_text = payload.title, payload.company, payload.raw_text
    jd.parsed = parse_job_description(payload.raw_text, payload.title)
    db.commit()
    db.refresh(jd)
    return jd_out(jd)


@router.delete("/job-descriptions/{jd_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_jd(jd_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    jd = db.get(JobDescription, jd_id)
    if not jd or jd.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job description not found")
    db.delete(jd)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/resume-comparisons", status_code=status.HTTP_201_CREATED, dependencies=[Depends(ai_rate_limit)]
)
def compare(payload: CompareIn, user: User = Depends(student_only), db: Session = Depends(get_db)):
    resume = _own_resume(db, user, payload.resume_id)
    jd = db.get(JobDescription, payload.job_description_id)
    if not jd or jd.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job description not found")
    if resume.status != "processed":
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Resume has not been processed successfully yet"
        )
    report = compare_resume_to_job(resume.extraction, resume.analysis, jd.parsed)
    record = ResumeComparison(user_id=user.id, resume_id=resume.id, job_description_id=jd.id, report=report)
    db.add(record)
    svc.audit(db, user.id, "resume.compare", str(record.id))
    db.commit()
    db.refresh(record)
    return {
        "id": str(record.id),
        "resume_id": str(resume.id),
        "job_description_id": str(jd.id),
        "report": report,
        "created_at": record.created_at.isoformat() if record.created_at else None,
    }


@router.get("/resume-comparisons")
def list_comparisons(user: User = Depends(student_only), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(ResumeComparison)
        .where(ResumeComparison.user_id == user.id)
        .order_by(ResumeComparison.created_at.desc())
    )
    return [
        {
            "id": str(r.id),
            "resume_id": str(r.resume_id),
            "job_description_id": str(r.job_description_id),
            "report": r.report,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
