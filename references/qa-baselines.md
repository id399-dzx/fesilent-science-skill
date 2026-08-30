# QA threshold calibration

`qa_compare.py` always enforces exact dimensions. It reports SSIM, edge recall, CIEDE2000 mean/p95, legacy ΔE76, and optional LPIPS availability. Do not treat an uncalibrated visual score as a universal 1:1 guarantee.

Create separate threshold profiles for:

- flat scientific diagrams;
- monochrome or chemical line art;
- watercolor, transparent, or continuous-tone scientific illustrations.

Each profile is a UTF-8 JSON object. Supported keys are `ssim_min`, `edge_recall_min`, `delta_e2000_mean_max`, `delta_e2000_p95_max`, and the legacy `delta_e76_mean_max`.

Example shape only—not a recommended universal threshold:

```json
{
  "profile": "watercolor-calibrated-YYYY-MM-DD",
  "ssim_min": 0.9,
  "edge_recall_min": 0.85,
  "delta_e2000_mean_max": 8.0,
  "delta_e2000_p95_max": 20.0
}
```

Calibrate with representative approved/rejected pairs. Record the source class, Illustrator version, Image Trace preset, sample count, and false-pass/false-fail review. Until such a profile exists, use the report diagnostically and make only hard invariants blocking.
