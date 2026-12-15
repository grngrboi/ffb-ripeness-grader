# Colour (HSV) baseline: test report

Made 09 December 2026, 05:19 from `results_kaggle2/labels_eval.csv`.

## In short

- **With the paper's original settings (Test A1):** 53 of 259 test bunches graded the same as the label (20.5%).
- **With settings calibrated on your photos (Test A2):** 84 of 259 test bunches graded the same as the label (32.4%).

Wang et al. (2024) report 85–86% on their own 50 bunches.

## How this test was done

1. Dataset: Kaggle_2_best_fit (hadeemadadum, 4 grades). Calibration used 30 bunches drawn from the dataset's **train** split (`labels_train.csv`); testing used its **valid + test** splits (259 bunches, `labels_eval.csv`), the same held-out photos the YOLO model should be tested on. A bunch is never in both.
2. The paper set its colour threshold from 30 sample bunches (Section 4). The same was done here: the program tried every combination of colour settings and grade cut-offs on the calibration bunches and kept the best.
3. The test bunches were then graded twice, once with the paper's settings (A1) and once with the calibrated settings (A2). Only test bunches count in the scores.

## Calibration

- Bunches used: 30
- Grades present: unripe, under-ripe, ripe, overripe
- Score on the calibration bunches themselves: 67%. Expect the test score to be lower; the test bunches were not seen during calibration.

## Settings: the paper's against the ones used

| Setting | What it means | Paper (A1) | Calibrated (A2) |
|---|---|---|---|
| Which colours count | 0 = red, 0.08 = orange, 0.17 = yellow | any colour | 0.90 → red → 0.10 |
| How strong the colour must be | 0 = grey, 1 = vivid | 0.68 or more | 0.80 or more |
| How bright it must be | 0 = black, 1 = white | 0.00 or more | 0.20 or more |
| Unripe up to | % of the bunch ripe-coloured | 20% | 2.31% |
| Under-ripe up to |  | 45% | 2.85% |
| Ripe up to (above = overripe) |  | 65% | 6.46% |

Why calibrate: the paper's 0.68 colour-strength threshold was tuned on the paper's own photos, camera and lighting. Copying the number to other photos does not copy how it was found.

## Grade by grade (test bunches)

How many bunches of each grade the program found (its hit rate).

| Grade | Test bunches | Paper (A1) | Calibrated (A2) |
|---|---|---|---|
| unripe | 54 | 94% | 85% |
| under-ripe | 101 | 2% | 9% |
| ripe | 70 | 0% | 36% |
| overripe | 34 | 0% | 12% |

## Photos worth a look

65 test photos break the method's assumption of one bunch on a plain background. Their grades still count. The first few:

- `Ripe9`: almost the whole photo was taken as the bunch: the background could not be separated
- `UnderRipe59`: almost the whole photo was taken as the bunch: the background could not be separated
- `OverRipe45`: almost the whole photo was taken as the bunch: the background could not be separated
- `UnderRipe134`: almost the whole photo was taken as the bunch: the background could not be separated
- `OverRipe57`: almost the whole photo was taken as the bunch: the background could not be separated
- `Ripe2`: almost the whole photo was taken as the bunch: the background could not be separated
- `UnderRipe167`: almost the whole photo was taken as the bunch: the background could not be separated
- `Ripe1`: almost the whole photo was taken as the bunch: the background could not be separated
- `Ripe72`: almost the whole photo was taken as the bunch: the background could not be separated
- `Ripe187`: almost the whole photo was taken as the bunch: the background could not be separated
- `Ripe223`: almost the whole photo was taken as the bunch: the background could not be separated
- `UnderRipe283`: almost the whole photo was taken as the bunch: the background could not be separated
- `UnderRipe229`: almost the whole photo was taken as the bunch: the background could not be separated
- `Ripe113`: almost the whole photo was taken as the bunch: the background could not be separated
- `Unripe123`: almost the whole photo was taken as the bunch: the background could not be separated

## Files

- `baseline_settings.json`: the calibrated settings, in plain words
- `results_A1.csv`, `results_A2.csv`: one row per test bunch
- `summary.json`: the exact numbers for the report (confusion matrices, precision and recall)
