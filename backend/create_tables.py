from app.database import engine, Base
from app.models.publication import Publication

Base.metadata.create_all(bind=engine)

print("Tables créées avec succès")