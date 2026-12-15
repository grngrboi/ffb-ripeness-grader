# Colour (HSV) baseline: test report

Made 01 December 2026, 22:28 from `labels.csv`.

## In short

- **With the paper's original settings (Test A1):** 435 of 1350 test bunches graded the same as the label (32.2%).
- **With settings calibrated on your photos (Test A2):** 633 of 1350 test bunches graded the same as the label (46.9%).

Wang et al. (2024) report 85–86% on their own 50 bunches.

## How this test was done

1. The labelled bunches were split into 30 calibration bunches and 1350 test bunches. A bunch is never in both.
2. The paper set its colour threshold from 30 sample bunches (Section 4). The same was done here: the program tried every combination of colour settings and grade cut-offs on the calibration bunches and kept the best.
3. The test bunches were then graded twice, once with the paper's settings (A1) and once with the calibrated settings (A2). Only test bunches count in the scores.

## Calibration

- Bunches used: 30
- Grades present: unripe, ripe, overripe
- Score on the calibration bunches themselves: 60%. Expect the test score to be lower; the test bunches were not seen during calibration.
- **No photos of: under-ripe.** The calibrated settings never give that grade.

## Settings: the paper's against the ones used

| Setting | What it means | Paper (A1) | Calibrated (A2) |
|---|---|---|---|
| Which colours count | 0 = red, 0.08 = orange, 0.17 = yellow | any colour | any colour |
| How strong the colour must be | 0 = grey, 1 = vivid | 0.68 or more | 0.50 or more |
| How bright it must be | 0 = black, 1 = white | 0.00 or more | 0.50 or more |
| Unripe up to | % of the bunch ripe-coloured | 20% | 2.19% |
| Under-ripe up to |  | 45% | 2.19% |
| Ripe up to (above = overripe) |  | 65% | 2.93% |

Why calibrate: the paper's 0.68 colour-strength threshold was tuned on the paper's own photos, camera and lighting. Copying the number to other photos does not copy how it was found.

## Grade by grade (test bunches)

How many bunches of each grade the program found (its hit rate).

| Grade | Test bunches | Paper (A1) | Calibrated (A2) |
|---|---|---|---|
| unripe | 450 | 95% | 56% |
| ripe | 450 | 2% | 9% |
| overripe | 450 | 0% | 76% |

## Photos worth a look

364 test photos had black or white bars at the edges. The bars were cut off before looking for the bunch.

151 test photos break the method's assumption of one bunch on a plain background. Their grades still count. The first few:

- `Belum Masak (100)`: almost the whole photo was taken as the bunch: the background could not be separated
- `Belum Masak (101)`: almost the whole photo was taken as the bunch: the background could not be separated
- `Belum Masak (102)`: almost the whole photo was taken as the bunch: the background could not be separated
- `Belum Masak (105)`: almost the whole photo was taken as the bunch: the background could not be separated
- `Belum Masak (109)`: almost the whole photo was taken as the bunch: the background could not be separated
- `Belum Masak (112)`: almost the whole photo was taken as the bunch: the background could not be separated
- `Belum Masak (113)`: almost the whole photo was taken as the bunch: the background could not be separated
- `Belum Masak (115)`: almost the whole photo was taken as the bunch: the background could not be separated
- `Belum Masak (116)`: almost the whole photo was taken as the bunch: the background could not be separated
- `Belum Masak (120)`: almost the whole photo was taken as the bunch: the background could not be separated
- `Belum Masak (122)`: almost the whole photo was taken as the bunch: the background could not be separated
- `Belum Masak (123)`: almost the whole photo was taken as the bunch: the background could not be separated
- `Belum Masak (129)`: almost the whole photo was taken as the bunch: the background could not be separated
- `Belum Masak (144)`: almost the whole photo was taken as the bunch: the background could not be separated
- `Belum Masak (145)`: almost the whole photo was taken as the bunch: the background could not be separated

## Files

- `baseline_settings.json`: the calibrated settings, in plain words
- `results_A1.csv`, `results_A2.csv`: one row per test bunch
- `summary.json`: the exact numbers for the report (confusion matrices, precision and recall)
