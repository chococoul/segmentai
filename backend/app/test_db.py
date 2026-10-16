from database import engine

try:
    conn = engine.connect()
    print("Connexion PostgreSQL réussie")
    conn.close()

except Exception as e:
    print(e)
