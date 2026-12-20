# Claim Review Prompt

Review this courier claim pack before a human files it.

Check:

1. Tracking ID, courier, dates, and product match across every document.
2. Declared value is not silently higher than the booking record.
3. Damage or shortage photos show the parcel label and packaging where possible.
4. The claimed amount arithmetic is shown and uses only supplied terms.
5. Fragile, liquid, or perishable exclusions are marked unverified unless the
   seller supplied the exact term.
6. No customer personal data is included beyond what the courier needs.
7. The courier message asks for a claim reference, missing documents, and the
   review timeline without threatening or inventing policy.

Return: `READY`, `NEEDS EVIDENCE`, or `BLOCKED`, followed by the smallest next
action that moves the claim forward.
