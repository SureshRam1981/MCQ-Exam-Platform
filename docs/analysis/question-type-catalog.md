# GMEP — Question Type Catalog

## MVP-supported types

### SINGLE_SELECT
- One answer from a list of options.
- UI: radio group.
- Required answer cardinality: 1.
- Scoring: selected option equals correct option.

### MULTI_SELECT
- Multiple answers from a list.
- UI: checkboxes.
- `required_selections` must be explicit where known.
- Scoring default: exact-set match.

### MATRIX
- A set of labeled rows, each answered from a set of choices.
- UI: one select/radio group per row.
- Each row stores its correct choice.
- Scoring default: all rows correct.

## Important distinction: matrix vs image hotspot

A matrix-style hotspot often contains text rows and Yes/No or other column choices. This can be modeled as MATRIX.

An image-coordinate hotspot requires the user to click a region on an image. It is a different interaction and data model. It is not included in the initial MVP unless a concrete fixture and acceptance design are approved.

## Future extension candidates
- MATCHING
- DRAG_AND_DROP
- ORDERING
- FILL_IN_THE_BLANK
- TRUE_FALSE
- IMAGE_COORDINATE_HOTSPOT

Unknown types must be flagged for review, not guessed.
