"""The rig's own description of itself: what each channel means, and where it is.

- `schema/channels.v1.json`: WHAT a channel is.
- `hardware/<pinout>.json`: WHERE it is on this box generation.
- `<data_dir>/hardware/wiring.json`: the operator's own, which REPLACES the shipped pair
  (`wiring_store.py`).
- `<data_dir>/strobes/vocabulary.json`: the strobe codes, seeded from
  `schema/strobe_vocab.default.json`.

`definition.py` owns every write to them.
"""
