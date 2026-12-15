"""
Check the grading rule against a reference set of 50 bunches: front %,
back %, average %, manual grade, and the expected OK / Misclassified
status.

Runs without images: it applies the grading rule to the reference average
percentages and compares the resulting statuses and accuracy.
"""
from hsv_baseline import HSVParams, classify, evaluate

# (no, front, back, average, manual grade, expected status)
REFERENCE = [
    (1, 16.58, 18.46, 17.52, "unripe", "OK"), (2, 56.15, 48.52, 52.34, "ripe", "OK"),
    (3, 66.49, 50.46, 58.47, "ripe", "OK"), (4, 26.45, 29.48, 27.97, "under ripe", "OK"),
    (5, 25.15, 36.46, 30.80, "under ripe", "OK"), (6, 30.50, 14.46, 22.48, "under ripe", "Misclassified"),
    (7, 40.51, 60.15, 50.33, "ripe", "OK"), (8, 64.16, 75.16, 69.66, "over ripe", "OK"),
    (9, 47.15, 51.24, 49.19, "ripe", "OK"), (10, 57.85, 67.15, 62.50, "ripe", "OK"),
    (11, 10.85, 6.48, 8.66, "unripe", "OK"), (12, 64.16, 50.48, 57.32, "ripe", "OK"),
    (13, 52.36, 40.16, 46.26, "ripe", "Misclassified"), (14, 64.19, 55.70, 59.94, "ripe", "OK"),
    (15, 47.50, 52.15, 49.82, "ripe", "OK"), (16, 61.18, 69.16, 65.17, "over ripe", "Misclassified"),
    (17, 36.14, 38.94, 37.54, "under ripe", "OK"), (18, 80.30, 85.05, 82.67, "over ripe", "OK"),
    (19, 39.48, 40.50, 39.99, "under ripe", "OK"), (20, 54.61, 63.15, 58.88, "ripe", "OK"),
    (21, 11.67, 15.36, 13.52, "unripe", "OK"), (22, 30.26, 36.15, 33.20, "under ripe", "OK"),
    (23, 65.15, 69.48, 67.31, "over ripe", "OK"), (24, 25.48, 23.48, 24.48, "under ripe", "OK"),
    (25, 41.36, 43.31, 42.34, "under ripe", "Misclassified"), (26, 57.15, 58.95, 58.05, "ripe", "OK"),
    (27, 66.49, 59.15, 62.82, "ripe", "OK"), (28, 50.18, 39.46, 44.82, "ripe", "OK"),
    (29, 58.15, 25.48, 41.81, "ripe", "OK"), (30, 10.32, 16.80, 13.56, "unripe", "OK"),
    (31, 51.37, 54.98, 53.17, "ripe", "OK"), (32, 81.37, 70.26, 75.81, "over ripe", "OK"),
    (33, 53.36, 55.70, 54.53, "ripe", "OK"), (34, 56.70, 53.32, 55.01, "ripe", "OK"),
    (35, 70.33, 50.36, 60.35, "ripe", "OK"), (36, 49.61, 60.32, 54.97, "ripe", "OK"),
    (37, 53.32, 58.32, 55.82, "ripe", "OK"), (38, 39.14, 42.15, 40.65, "under ripe", "OK"),
    (39, 59.32, 62.36, 60.84, "ripe", "OK"), (40, 13.46, 20.16, 16.81, "unripe", "OK"),
    (41, 50.67, 40.24, 45.45, "ripe", "Misclassified"), (42, 49.36, 58.34, 53.85, "ripe", "OK"),
    (43, 48.49, 80.36, 64.43, "ripe", "Misclassified"), (44, 61.36, 62.70, 62.03, "ripe", "Misclassified"),
    (45, 56.48, 52.36, 54.42, "ripe", "OK"), (46, 59.36, 57.98, 58.67, "ripe", "OK"),
    (47, 39.64, 36.47, 38.06, "under ripe", "OK"), (48, 57.47, 53.25, 55.36, "ripe", "OK"),
    (49, 59.36, 61.59, 60.48, "ripe", "OK"), (50, 44.47, 49.69, 47.08, "ripe", "OK"),
]

p = HSVParams()
y_true, y_pred, disagree, avg_err = [], [], [], []
for no, f, b, avg, manual, status in REFERENCE:
    if abs((f + b) / 2 - avg) > 0.011:
        avg_err.append((no, f, b, avg, round((f + b) / 2, 3)))
    pred = classify(avg, p)
    ours = "OK" if pred == manual else "Misclassified"
    y_true.append(manual)
    y_pred.append(pred)
    if ours != status:
        disagree.append((no, avg, manual, pred, status, ours))

ev = evaluate(y_true, y_pred)
expected_ok = sum(s == "OK" for *_, s in REFERENCE)

print(f"Manual grade counts: " + ", ".join(
    f"{c}={y_true.count(c)}" for c in ["unripe", "under ripe", "ripe", "over ripe"]))
print(f"Expected status column: {expected_ok}/50 OK = {expected_ok*2}%")
print(f"Grading rule applied to the reference averages: {ev['accuracy']*100:.0f}%\n")

print("Rows where the grading rule disagrees with the expected status:")
print(f"{'no':>3} {'avg%':>6}  {'manual':<11} {'rule says':<12} expected  ours")
for no, avg, m, pr, st, ou in disagree:
    print(f"{no:>3} {avg:>6.2f}  {m:<11} {pr:<12} {st:<7} {ou}")

print("\nRows whose average != (front+back)/2:", avg_err or "none")

print("\nConfusion matrix (rows = manual, cols = grading rule on reference averages):")
cats = ev["confusion_matrix"]["rows=true, cols=predicted"]
print(" " * 12 + "".join(f"{c[:10]:>11}" for c in cats))
for c, row in zip(cats, ev["confusion_matrix"]["matrix"]):
    print(f"{c:<12}" + "".join(f"{v:>11}" for v in row))
print("\nPer class:")
for c, m in ev["per_class"].items():
    print(f"  {c:<11} precision {m['precision']:.2f}  recall {m['recall']:.2f}  n={m['support']}")
