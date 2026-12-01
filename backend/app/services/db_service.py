import pandas as pd
from sqlalchemy import text

from app.database import engine


def load_db_data():

    # `is_active` filtre les offres qui ont quitté la page source : elles
    # sont conservées en base (jamais supprimées) mais ne doivent plus
    # apparaître dans la vue « page du jour ».
    query = """
    SELECT *
    FROM publications
    WHERE is_active
    """

    return pd.read_sql(
        text(query),
        engine
    )

def load_tenders():

    query = """
        SELECT *
        FROM tenders
        WHERE is_active
    """

    return pd.read_sql(
        text(query),
        engine
    )