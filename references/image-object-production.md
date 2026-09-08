# Assisted image-object production

Use `scripts/run_image_object.ps1 -InputImage SOURCE -ObjectPlan PLAN -OutputRoot OUTPUT`
for the source-bound single-object native-vector pilot. It invokes the image-region
producer, compiles its generated scene, creates a separate Illustrator document,
plays native paths and gradients, and tests each named part by hide/move/recolor.
It also tests whole-object hide/move, checks against reviewed local masks, opens
a uniquely named saved-file copy and compares its rendered RGBA, and writes
`assessment.json` plus `comparison.png`. These results are separate from route
counts and compilation success. Read the assessment before declaring completion.

The agent must inspect the image and author a reviewed `image-object-plan-1.0`:
source SHA-256, canonical canvas, object ID, evaluation bbox, and semantic parts.
Each part has a reviewed polygon, role, gradient axis, observed/inferred structure,
optional owning region (`inside`), and foreground IDs excluded from material samples.
This is assisted anatomical decomposition, not automatic arbitrary-image recognition.
The source-bound red-cell example must never be applied to a different image.

The producer fits semantic region boundaries to cubic paths and estimates opaque
piecewise-linear RGB gradients from source samples. It does not quantize the whole
image, call Image Trace, embed textures, or estimate physical transparency. Mask
PNGs are QA evidence only. Object source methods/counts and union mask areas are
written to `production-report.json`; overlapping mask areas are not summed as if
they were disjoint. Source canvas coverage is distinct from object coverage.

For native-vector requests, missing plans require producing a reviewed plan or
reporting the missing producer capability. Never fall back to Image Trace/raster.
Subject-only output is not a reconstruction of the surrounding original image.

Acceptance is separate from successful rendering. `PRODUCED_NOT_ACCEPTED` remains
until anatomy, local appearance, save/reopen and declared edit cases are checked.
The paired move/hide check measures old-position residuals on tested native parts;
it does not prove reconstruction of occluded source fibres. Do not choose a full
canvas Background/Uncertain group to satisfy semantic editing QA. A source-underlay
or full-figure replacement claim requires its own reviewed underlay and transaction.
