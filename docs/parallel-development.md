# Parallel development and production release protocol

Product uses product-development; ETA uses eta-development. Only main deploys to Render (verify configuration before first release). No direct main writes by agents. Keep branches synchronized with main, open PRs, require successful CI on the exact head and resolve conflicts before release.

## Shared release mutex
Use the dedicated deployment-lock branch, never merge it into main. Acquire by GitHub Contents API create_file (not update_file) at .release-lock.json on deployment-lock, containing unique owner/run ID, PR number, head SHA and UTC acquisition time. Creation must fail if file exists. On any ambiguous response, read file and verify exact owner token; never overwrite another lock. If lock exists, continue branch work only. Do not steal expired locks automatically; investigate production and ask owner/user to recover abandoned lock. After acquisition recheck main/head and CI; merge with expected_head_sha. Hold until Render reports exact merge SHA, production smoke and passenger before/after checks finish, or rollback is verified. Release only by fetching lock on deployment-lock, verifying owner token, and deleting using exact blob SHA. No release if ownership uncertain. Manual releases must follow same protocol. Branch protection and automated enforcement are separate follow-up; this is a cooperative mutex, not a platform-enforced gate.

## ETA
Keep passenger-facing baseline unchanged; run challenger on identical inputs in shadow, persist algorithm version, prediction and actual arrival evidence privately. No promotion before existing holdout and regression criteria. Existing shadow_eta is a starting point, not proof of accuracy. Bound CPU, provider calls and storage; no extra paid infrastructure. 

## Acceptance
Test competing lock acquisitions before relying on mutex. Verify only main triggers Render deployment, CI passes on PRs, exact SHA and smoke results after merge. Never report unverified release as successful.
