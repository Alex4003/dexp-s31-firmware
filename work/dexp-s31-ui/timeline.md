# Timeline (append-only)

## 2026-11-27T09:38:06.8703281+03:00 | lead | init
- action: case-init
- command_or_ref: skills/scripts/case-init.ps1
- result_summary: case directory created; scope ready_for_act=true
- artifacts: [scope.md, workitems.md]
- evidence_ids: []
- decision_delta: [case_initialized]
- carry_forward_refs: [scope.md]
- next: open PRIMARY SKILL.md and ACT within scope
## 2026-11-27T10:59:52+03:00 | lead | static-analysis
- action: decode BMP0 and disassemble BASE.RKW with reverse-skill radare2 workflow
- command_or_ref: skills/radare2/scripts/recon.ps1; radare2 ARM32 manual analysis
- result_summary: graphics format decoded; ARM code, object bounds and main-screen dimensions confirmed
- artifacts: [evidence/E-001.md, evidence/E-002.md, evidence/E-003.md, evidence/bmp0-preview.png, evidence/bmp0-fullscreen-preview.png]
- evidence_ids: [E-001, E-002, E-003]
- decision_delta: [phase=triage->static, ui_coordinate_patching=feasible_but_per_screen]
- carry_forward_refs: [scope.md, workitems.md]
- next: select a concrete screen and element before preparing a patched copy

## 2026-11-27T12:32:15+03:00 | lead | module-interface-analysis
- action: parse ebook.BIN startup, loader and host-call interfaces
- command_or_ref: radare2 ARM32 analysis at 0x63b00000 and BASE loader at 0x601febf8
- result_summary: fixed module base and 51 BASE-to-ebook call stubs found; 11 semihosting operations mapped
- artifacts: [evidence/E-004.md, evidence/E-005.md, evidence/ebook-call-table.tsv]
- evidence_ids: [E-004, E-005]
- decision_delta: [module_hooking=preferred_over_full_replacement, function_names=mostly_unresolved]
- carry_forward_refs: [scope.md, workitems.md, evidence/E-002.md]
- next: resolve semantics of individual call stubs from their BASE call sites

## 2026-11-27T12:32:15+03:00 | lead | semantic-mapping
- action: resolve BASE-to-ebook call stubs through direct call sites and target disassembly
- command_or_ref: ARM BL scan; radare2 functions around BASE 0x601b9ab8..0x601bd438
- result_summary: 196 direct calls; page navigation, TOC, metadata and document lifecycle operations named with confidence labels
- artifacts: [evidence/E-006.md, evidence/ebook-call-map.tsv]
- evidence_ids: [E-006]
- decision_delta: [known_extension_points=page_navigation_and_document_lifecycle, unresolved_functions_remain]
- carry_forward_refs: [scope.md, workitems.md, evidence/E-004.md, evidence/E-005.md]
- next: choose a concrete reader behavior to intercept or resolve remaining stubs as needed

## 2026-11-27T15:14:53+03:00 | lead | experimental-patch
- action: create separate patched BASE.RKW and STRINGID.BIN files
- command_or_ref: apply_menu_patch.py
- result_summary: five compact menu entries and Library rename; independent static checks pass
- artifacts: [evidence/E-007.md, apply_menu_patch.py, patched/SYSTEM/BASE.RKW, patched/SYSTEM00/BASE.RKW, patched/RESOURCE/SID/STRINGID.BIN]
- evidence_ids: [E-007]
- decision_delta: [layout=compact_five_items, runtime_validation=pending]
- carry_forward_refs: [scope.md, workitems.md, evidence/E-003.md]
- next: build a separate IMG and test on the device with original firmware retained
