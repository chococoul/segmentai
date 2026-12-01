"""SegmentAI data platform.

Bronze (append-only Parquet) -> Silver/Gold (dbt + DuckDB) -> marts PostgreSQL.

Le paquet ne dépend d'aucun service web : il peut être lancé par l'API, par
n8n ou à la main depuis `backend/`.
"""

__all__ = ["bronze", "ddl", "export", "scoring"]
