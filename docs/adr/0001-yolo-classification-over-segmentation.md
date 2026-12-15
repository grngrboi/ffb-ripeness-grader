---
status: accepted
---

# YOLO image classification grades the bunch; HSV is the baseline

The approved proposal (22 Oct 2026) used YOLOv8 segmentation only to isolate the fruit surface, with the HSV ripe-area method of Wang et al. (2024) deciding the grade. A reproduction of that method on a public dataset reached 32.5% accuracy, showing that its fixed thresholds do not transfer to other cameras and lighting, so on 28 Oct 2026 the supervisor approved one YOLO model that grades the bunch directly, with HSV kept as the baseline (confirmed 12 Nov). On 1 Dec 2026 the model task was narrowed from detection to image classification, because each photo shows one bunch framed by the user, so localisation adds annotation cost and browser post-processing without adding information. YOLO26n-cls is the primary model for its CPU speed and size in the browser; YOLOv8n-cls is trained on the same data as the comparison and fallback, and replaces it only if it is more than 2 percentage points higher in validation macro F1.

## Considered Options

- Segmentation + HSV grading (approved proposal): rejected, the grade still rests on non-transferable thresholds.
- YOLO detection with ripeness classes (28 Oct plan): rejected, needs box labels and NMS for no gain on single-bunch photos.
- YOLO image classification (chosen).

## Consequences

- The project title approved on 22 Oct no longer describes the method; a title change needs supervisor/coordinator approval.
- Problem 1.3.3 (classifiers give no checkable basis) now applies to the project's own model, so each grade is shown with its confidence and the ripe-area percentage as a colour measure, and the usefulness of that measure is evaluated.
- Empty, abnormal and non-bunch photos cannot be rejected by the model; this is an assumption and a stated limitation.
