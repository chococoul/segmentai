import pandas as pd
from sqlalchemy import text

from app.database import engine


def load_db_data():

    query = """
    SELECT *
    FROM publications
    """

    return pd.read_sql(
        text(query),
        engine
    )

def load_tenders():

    query = """
        SELECT *
        FROM tenders
    """

    return pd.read_sql(
        text(query),
        engine
    )