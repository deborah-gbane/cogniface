import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text


# Charger les variables du fichier .env
load_dotenv()


# Récupérer les informations PostgreSQL
DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_NAME = os.getenv("DB_NAME")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")


# Construire l'URL de connexion PostgreSQL
DATABASE_URL = (
    f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}"
    f"@{DB_HOST}:{DB_PORT}/{DB_NAME}"
)


# Créer la connexion à PostgreSQL
engine = create_engine(DATABASE_URL)


def tester_connexion():
    """
    Teste la connexion entre Python et PostgreSQL.
    """

    try:
        with engine.connect() as connexion:
            resultat = connexion.execute(
                text("SELECT current_database();")
            )

            base = resultat.scalar()

            print("✅ Connexion PostgreSQL réussie")
            print(f"🗄️ Base utilisée : {base}")

    except Exception as erreur:
        print("❌ Erreur de connexion PostgreSQL")
        print(erreur)


if __name__ == "__main__":
    tester_connexion()
