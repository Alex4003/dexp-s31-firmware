# Work Items

| ID | title | role | targets | surface | status | evidence | notes |
|----|-------|------|---------|---------|--------|----------|-------|
| WI-001 | Establish scope and auth | lead | case | process | done | | own offline firmware |
| WI-002 | Parse BMP0 resources | lead | BMP0.BIN | resources | done | E-001 | 672 images decoded |
| WI-003 | Identify BASE.RKW | lead | BASE.RKW | binary | done | E-002 | ARM32 LE, base 0x60000000 |
| WI-004 | Assess UI coordinate patching | lead | BASE.RKW | binary | done | E-003 | object bounds and draw calls found |
| WI-005 | Parse ebook.BIN entry and system interfaces | lead | ebook.BIN | binary | done | E-004,E-005 | fixed base, 51 call stubs, 11 semihosting wrappers |
| WI-006 | Resolve ebook.BIN call semantics | lead | BASE.RKW,ebook.BIN | binary | done | E-006 | navigation, TOC, metadata, lifecycle named; rest marked unresolved |
| WI-007 | Prepare five-item menu patch | lead | BASE.RKW,STRINGID.BIN | binary | done | E-007 | static verification passed; device test pending |

## Coverage
- [ ] Recon/analysis complete for in_scope assets
- [ ] Critical/High candidates triaged (or N/A for pure RE)
- [ ] Validated findings have Evidence (E-*)
- [ ] Path documented (attack/call/solve)
- [ ] Timeline continuous across major phases
- [ ] Report via docs-generator
- [ ] field-journal anonymized

## Refs
- skills/ops/timeline-workitem.md
- skills/ops/evidence-finding-path.md