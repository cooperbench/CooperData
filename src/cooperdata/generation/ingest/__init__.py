"""Ingest stage: GitHub repo → task directories."""

from cooperdata.generation.ingest.collect import collect_and_filter
from cooperdata.generation.ingest.onboard import run_pipeline as onboard_tasks

__all__ = ["collect_and_filter", "onboard_tasks"]
