# QA threshold calibration

`qa_compare.py` always enforces exact dimensions. It reports grayscale and RGB SSIM, edge recall/precision/F1, CIEDE2000 mean/p95, legacy ΔE76, and optional LPIPS availability. With `--regions semantic-scene.json`, it also reports the same measurements per semantic mask or bbox. Do not treat an uncalibrated visual score as a universal 1:1 guarantee.

Create separate threshold profiles for:

- flat scientific diagrams;
- monochrome or chemical line art;
- watercolor, transparent, or continuous-tone scientific illustrations.

Each profile is a UTF-8 JSON object. Supported keys are `ssim_min`, `ssim_rgb_min`, `edge_recall_min`, `edge_precision_min`, `edge_f1_min`, `delta_e2000_mean_max`, `delta_e2000_p95_max`, and the legacy `delta_e76_mean_max`.

Example shape only—not a recommended universal threshold:

```json
{
  "profile": "watercolor-calibrated-YYYY-MM-DD",
  "ssim_min": 0.9,
  "ssim_rgb_min": 0.88,
  "edge_recall_min": 0.85,
  "edge_precision_min": 0.85,
  "edge_f1_min": 0.85,
  "delta_e2000_mean_max": 8.0,
  "delta_e2000_p95_max": 20.0
}
```

Calibrate with representative approved/rejected pairs. Record the source class, Illustrator version, Image Trace preset, sample count, and false-pass/false-fail review. Until such a profile exists, use the report diagnostically and make only hard invariants blocking.
