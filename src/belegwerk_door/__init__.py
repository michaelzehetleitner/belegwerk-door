"""The Belegwerk MCP door."""

# The ten tools register when their module is imported, so the package imports the server
# itself: the tool order is then the one server.py lists, whichever module a caller reaches
# for first (the split of 2026-08-24 made that order depend on the import path otherwise).
from . import server as server

__all__ = []
