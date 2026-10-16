from sqlalchemy import (
    Column,
    Integer,
    String,
    Date
)

from app.database import Base


class Publication(Base):
    __tablename__ = "publications"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    nom_entreprise = Column(String)
    date_publication = Column(String)

    type_publication = Column(String)

    montant_fcfa = Column(Integer)

    secteur = Column(String)

    ville = Column(String)