"""Nettoyage de la note de test écrite pendant la validation P0.

Usage : .venv\\Scripts\\python.exe cleanup_test_note.py
"""

from sqlalchemy import text

from app.database import engine


def main():
    with engine.begin() as conn:
        result = conn.execute(
            text(
                "DELETE FROM client_notes "
                "WHERE id = :id AND note LIKE :motif"
            ),
            {"id": 2, "motif": "Note de test P0%"},
        )
        print("lignes supprimees :", result.rowcount)

    with engine.begin() as conn:
        rows = conn.execute(
            text(
                "SELECT id, organisation, note "
                "FROM client_notes ORDER BY id"
            )
        ).fetchall()

    print("notes restantes :", [tuple(row) for row in rows])


if __name__ == "__main__":
    main()
