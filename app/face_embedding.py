from insightface.app import FaceAnalysis


# Seuls ces deux modèles servent : les trois autres de buffalo_l
# (âge, points 2D et 3D) multiplient le temps de calcul par cinq.
app = FaceAnalysis(
    name="buffalo_l",
    allowed_modules=["detection", "recognition"],
)

app.prepare(ctx_id=0, det_size=(640, 640))
