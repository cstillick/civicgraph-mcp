"""Source adapters: fetch within the slice -> raw snapshot -> normalized records.

Each adapter mirrors the same pattern (snapshot then normalize) and emits the
common ``StagingRecord`` shape. See ``adapters/base.py``.
"""
