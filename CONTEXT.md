# Oil Palm FFB Ripeness Grading

The language of the FYP: grading harvested oil palm fresh fruit bunches (FFB) by ripeness, in the field and offline. Used across Chapters 1–3 and the defence.

## Bunches and ripeness

**Fresh fruit bunch (FFB)**:
One harvested oil palm bunch, the unit that is graded.
_Avoid_: fruit, palm fruit (when the whole bunch is meant)

**Ripeness category**:
One of the four outcomes a bunch can be given: unripe, under-ripe, ripe, overripe (graders' terms: belum masak, kurang masak, masak, terlalu masak).
_Avoid_: grade (for the label itself), level, stage

**Class**:
A ripeness category as seen by the model, i.e. one output of the classifier. Used only when talking about the model.
_Avoid_: category (in model/metrics context)

**Grade**:
The ripeness category assigned to one specific bunch, by a grader or by the system.
_Avoid_: result, prediction (in user-facing text)

## People

**Grader**:
A person trained to assign ripeness categories to bunches, at an estate or mill.
_Avoid_: inspector, assessor

**Independent smallholder**:
A small-scale oil palm grower who is not part of an estate or scheme; the term used in official statistics.
_Avoid_: small farmer, planter

**Farmer**:
The user role for an independent smallholder who grades their own bunches with the phone app.
_Avoid_: smallholder (when the user role is meant)

**Supervisor**:
The user role that reviews synchronised grades in the web app; an estate manager in practice. Not the FYP supervisor.
_Avoid_: manager, admin

## Grading

**Grading**:
Assigning a ripeness category to a bunch; what graders and the system do.
_Avoid_: classification (for the human or end-to-end act)

**Classification**:
What the model does: mapping one photograph to a probability for each class.
_Avoid_: grading (for the model step alone)

**Baseline**:
The reproduced HSV ripe-area method of Wang et al. (2024), the reference that the model is compared against.
_Avoid_: old method, traditional method

**Ripe-area percentage**:
The share of a bunch's pixels that the baseline counts as ripe-coloured; shown beside a grade as a colour measure, with no category attached.
_Avoid_: ripeness score, HSV grade

**Confidence level**:
The calibrated certainty of a grade, shown to users as high, medium or low rather than a raw percentage.
_Avoid_: confidence score, probability (in user-facing text)

**Uncertain grade**:
A grade saved after two low-confidence retakes; it shows the most likely category and leaves the decision to the farmer or grader.
_Avoid_: failed grade, error

**Inspection**:
One saved grading of one bunch on the phone: its grade, confidence level, per-class probabilities, a thumbnail and its synchronisation status. Uncertain grades are saved as inspections too.
_Avoid_: record, scan, entry
