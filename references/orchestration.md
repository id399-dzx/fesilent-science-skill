# Job orchestration and component routing

Read this reference when starting, resuming, diagnosing, or extending a drawing job.

## Unified job state

Every `run_from_image.ps1` job owns `<job>-job-state.json`. Schema 1.0 advances only through adjacent phases:

`INITIALIZED → INPUT_PREPARED → ROUTED → TEXT_VALIDATED → RENDERING → RENDERED → QA_PASSED → COMPLETED`

Any exception after initialization records `FAILED` plus the last successful phase. Resume with the same source, requested mode, hybrid flag, and job directory by passing `-ResumeJob`; a source-hash or execution-profile mismatch is fatal. Repeating an already completed phase is a no-op, but skipping a phase is rejected.

## Artifact ledger

Every job owns `<job>-artifact-ledger.json`. Each record contains a semantic role, absolute path, SHA-256, byte size, producer, timestamp, and required flag. Validate every required artifact before completion. Record the final AI and canonical QA render before the QA report, so a passing report cannot silently refer to a different output.

Do not put the changing job-state file itself in the ledger. The final result points to both contracts.

## Component channel plan

`build_channel_plan.py` creates `<job>-channel-plan.json` from the canonical image, text manifest, global mode report, and optional semantic manifest.

- `renderer` or `render_mode` on a semantic object is authoritative when it is one of `flat-science`, `reference-fidelity`, `native-illustrator`, `native-vector`, or `live-text`. `native-vector` normalizes to `native-illustrator` in new plans.
- Otherwise, semantic type and local crop metrics select a candidate renderer.
- Text always uses `live-text`.
- A supplied `-NativeSceneManifest` binds the job to the semantic-path producer hash and selects `native-illustrator`; without that manifest, auto routing does not invent authored paths.
- If all non-text channels resolve to one engine, `recommended_execution_mode` may refine the global auto decision.
- If flat and fidelity channels coexist, the ordinary default remains global fidelity. Mixed execution requires explicit `-EnableHybrid` and all safety gates in [hybrid-routing.md](hybrid-routing.md).

## Production canary

`doctor-local.ps1 -RunProductionCanary` creates a uniquely named 64×64 temporary Illustrator document, a native path, and live text; saves AI; exports PNG; closes only that temporary document; and restores the original active document. Run it after an Illustrator/runtime update or when native save/export capability is uncertain.
