from typing import Annotated

from pydantic import BaseModel, StringConstraints


# Mêmes longueurs que les colonnes de sql/schema.sql.
Nom = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
Matricule = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)
]


class PersonneCreate(BaseModel):
    """
    Données nécessaires pour créer une personne.
    """

    nom: Nom
    prenom: Nom
    matricule: Matricule


class PersonneResponse(BaseModel):
    """
    Données retournées par l'API.
    """

    id: int
    nom: str
    prenom: str
    matricule: str
    actif: bool
