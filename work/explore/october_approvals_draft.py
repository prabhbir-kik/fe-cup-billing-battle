"""Record of the first October 2026 draft: the message rows Claude wrote after reading billing_followups.pdf.

Kept for the record only; the monthly run does not use it. The reviewed file is reference/approvals.csv, and
Gate 1 (verify_reference.py) checks every quote and amount there against the PDF text. For a new month, Claude
drafts approvals.csv directly from that month's messages (see .claude/skills/billing-review/SKILL.md).

Each row is one message that changes how the review treats a customer or workspace.
verify_reference.py checks every quote against the PDF text before the engine uses it.
"""
import csv, sys
out = sys.argv[1]
ZEP, ALD, WIL, CED, MER = "001e7f010081dd7AAA", "001cd754c8a00dfAAA", "00174337ea6baeeAAA", "0011e97a0fc9929AAA", "001cf5f649adb5cAAA"
rows = [
 ("MSG-2026-104","2026-10-14T14:00:00-06:00","Morgan Lee, Sales Director",f"{CED};{MER}","amendment_notice","","","","",
  "Terms come from executed documents AM-OF-2026-157 and AM-OF-2026-164",
  "The Cedar Harbor Labs allowance amendment and Meridian Process Systems platform upgrade are signed and effective October 16. Please use the executed documents for their terms and update the relevant systems."),
 ("MSG-2026-108","2026-10-28T11:00:00-06:00","Morgan Lee, Sales Director",ZEP,"concession_request","100.00","2026-10-01","2026-11-01","N",
  "Request only; approval is MSG-2026-109",
  "Zephyr Grove requested a USD 100 concession for October workflow usage after a service interruption."),
 ("MSG-2026-109","2026-10-29T15:00:00-06:00","Priya Shah, Controller",ZEP,"concession_approval","100.00","2026-10-01","2026-11-01","Y",
  "Reduce October usage consideration by USD 100; one credit only",
  "Approved: reduce Zephyr Grove October usage consideration by USD 100. | Do not apply a second concession."),
 ("MSG-2026-116","2026-11-03T10:15:00-07:00","Alex Chen, Billing",ALD,"credit_void_confirmation","50.00","2026-10-01","2026-11-01","",
  "Credit note cn_82a7ddd6e88e69 is void and has no credit effect",
  "The USD 50 Alder Fieldworks credit note cn_82a7ddd6e88e69 was created in error and voided before the NetSuite import."),
 ("MSG-2026-119","2026-11-04T09:30:00-07:00","Priya Shah, Controller","ALL","review_instruction","","","","",
  "Later invoices are evidence; later-service issues are follow-ups",
  "Use later invoices as evidence; later-service issues are follow-ups rather than a required November reconciliation."),
 ("MSG-2026-125","2026-11-05T13:00:00-07:00","Alex Chen, Revenue Accountant","ALL","extract_status","","","","",
  "October is open for supported adjustments; September is final",
  "October remains open for supported adjustments. September balances are finalized."),
 ("MSG-2026-130","2026-09-15T16:00:00-06:00","Morgan Lee, Sales Director",WIL,"onboarding_context","","2026-09-15","","",
  "Platform fee is chargeable from September 15; no September metered runs expected",
  "No metered production runs are expected during September onboarding. The platform subscription is chargeable during onboarding; there is no free subscription period."),
 ("MSG-2026-131","2026-11-06T10:00:00-07:00","Product Operations","pa_676b6b455e0887","ownership_hold","","","","",
  "Do not assign this workspace's usage to any customer until Product Operations verifies the owner",
  "Do not identify it by elimination from the customer list. Product Operations must verify ownership before Billing assigns usage."),
 ("MSG-2026-132","2026-11-06T11:00:00-07:00","Morgan Lee, Sales Director",WIL,"concession_request","250.00","2026-10-01","2026-11-01","N",
  "No credit and no revenue reduction; request is not approved",
  "Willow Passage has requested USD 250 off October usage. | This is a request only; I have no Controller approval and have not authorized Billing to issue a credit. The request does not establish ownership of any unverified workspace."),
 ("MSG-2026-133","2026-11-07T09:00:00-07:00","Priya Shah, Controller","ALL","review_authority","","","","",
  "Proposed billing documents use November issue dates; October-service adjustments post to October",
  "Billing documents proposed during this review use November issue dates, while supported October service adjustments retain the October posting period."),
]
cols = ["message_id","sent_at","sender","applies_to","event_type","amount_usd","service_start","service_end_exclusive",
        "controller_approved","effect_in_review","source_quote","source_document","extracted_by","reviewed_by"]
with open(out, "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh); w.writerow(cols)
    for r in rows: w.writerow(list(r) + ["billing_followups.pdf", "AI-read from PDF (Claude); quote verbatim", ""])
print(len(rows), "messages written")
