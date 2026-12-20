# Case Scope

## meta
- case_id: dexp-s31-ui
- created: 2026-11-27T09:38:06.8703281+03:00
- operator: local
- project_root: .
- primary_skill: ida-reverse/SKILL.md
- primary_id: R6
- lead_role: lead
- specialist_roles: []
- hint: firmware resource editing Rockchip RK28 BASE.RKW BMP0.BIN
- preset: offline-sample

## auth
- status: granted
- basis: own_system
- evidence_of_auth: preset:offline-sample (owner-operated local file)
- MUST NOT proceed if status != granted

## in_scope
- assets:
  - .\FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\RESOURCE\BID\BMP0.BIN
  - .\FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\SYSTEM\BASE.RKW
  - .\FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\APPDATA\ebook.BIN
- surfaces: [binary, resources]
- activities: [reverse, static_analysis]

## out_of_scope
- assets: []
- activities: [dos, phishing_real_users, unrestricted_exfil]

## network_profile
- mode: offline
- notes: |
    offline | lab_only | authorized_target_only | unrestricted_lab
    Change mode only after auth.status = granted.

## deliverables
- report: true
- field_journal: true
- diagrams: true
- timeline: true

## constraints
- timebox: {}
- stealth: low
- data_handling: anonymize

## signoff
- ready_for_act: true
- checklist:
  - [x] auth.status = granted
  - [x] in_scope.assets non-empty OR offline sample path set
  - [x] network_profile.mode chosen
  - [x] out_of_scope reviewed
  - [x] roles assigned (lead only)

## ops_refs
- skills/ops/scope-contract.md
- skills/ops/evidence-finding-path.md
- skills/ops/role-map.md
- skills/ops/timeline-workitem.md
- skills/ops/IDENTITY.md