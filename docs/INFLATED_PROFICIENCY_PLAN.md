# Previously inflated assessment-verified proficiency — reviewed plan

Status: PLAN ONLY. No production records have been rewritten, and none will
be without explicit owner approval of a specific option below.

## Background
Before the assessment-integrity remediation, the bank held 3–6 questions per
category, retakes re-served essentially the whole bank, per-answer feedback
acted as an oracle, and a single correct MCQ could record verified
proficiency up to 8/10 (max-only ratchet, no decay). QA reproduced a retake
rising 3.7% → 94.3% with verified proficiency 0.33 → 7.49 from memorised
answers. Existing `assessment_verified` evidence rows created under those
rules may therefore overstate proficiency. The remediation stops new
inflation (224-question bank, unseen-first selection, shuffled options,
feedback withheld until completion, novel-only proficiency with
distinct-evidence caps); it does not correct historical rows.

## Impact assessment (do first, read-only)
1. Count affected evidence rows: `assessment_verified` rows whose provenance
   attempt answered fewer than 2 distinct novel questions for that skill, or
   whose proficiency exceeds the new cap for its distinct-novel count.
2. Report counts and distribution only — no student names/emails in the
   report; IDs stay in the database.
3. Confirm how many are QA/test accounts vs genuine students. QA accounts
   are handled under the existing cleanup decision, separately.

## Options (owner chooses; none is silent)
- **A. Leave and disclose (recommended for the limited pilot).** Scores are
  already labelled preparation signals only, never shortlisting proof. New
  evidence follows the stricter rules; historical rows age out of relevance
  as students reassess. Zero data risk.
- **B. Cap in place.** One reviewed, backed-up migration caps each affected
  row at the new distinct-evidence cap, recording original value, reason and
  timestamp in the evidence payload for auditability. Requires: Neon backup
  branch, dry-run counts, owner approval of exact row count.
- **C. Expire and reassess.** Mark affected rows superseded and invite
  students to retake under the new bank. Most disruptive; only if scores are
  ever used beyond preparation signals.

## Safeguards for B/C if ever approved
Backup first; additive/auditable change only; no deletion of attempts or
answers (historical records stay compatible); verify gap reports before and
after on synthetic accounts; communicate to affected students before, not
after.
