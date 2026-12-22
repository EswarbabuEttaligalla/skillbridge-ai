# College Approval Workflow

## Student side
1. Search the directory on `/colleges` (or during registration).
2. If missing, submit a request (name, university, city, state, country,
   type, website). Website must be a valid http(s) URL.
3. Duplicate protection: an identical normalised name+location already in
   the directory, or an identical pending request, returns 409 with an
   explanation. Same name in a different city is a different college.
4. The student immediately receives an in-app notification
   ("Pending review by the SkillBridge AI Platform Administration team").
   Submitting a request does **not** verify affiliation.
5. Status is visible on `/colleges` → "Your college requests":
   Pending review / Approved / Rejected, submission date, review date,
   and the rejection reason when rejected.

## Platform Admin side (`/admin` → College requests)
- Filter by Pending review / Approved / Rejected / All; search by name,
  city or university; paginated list with requester name/email and date.
- **Approve**: duplicates are re-checked (normalised name+location or
  website host). An existing institution is linked/reactivated instead
  of creating a duplicate; otherwise a directory entry is created with a
  generated code and join code. The college becomes searchable
  immediately. The requester is notified in-app and by email.
- **Reject**: a non-empty reason is mandatory; it is stored, shown to the
  student, and included in their notification/email so they know what
  to correct before resubmitting.
- Decisions are transactional, record reviewer + timestamp + reason,
  write an audit log entry, and cannot be repeated (409).
- Email failure never removes the in-app notification; attempts are
  recorded in `email_deliveries` and visible in `/admin` → System & email.

## Affiliation verification (separate from directory approval)
Selected → student requests verification (Pending) → college staff or
platform admin approves (Verified) or rejects with a reason (back to
Selected, student notified). A verified affiliation cannot be downgraded
through the review queue. Join codes remain an optional instant path.
