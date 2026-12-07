"""Origen de la clasificación actual: quién puso lo que se ve hoy (§6.5)."""
from app.domain.history import origin_of


def test_regla():
    assert origin_of([(1, "import", None), (2, "rule:R", None)]) == "rule:R"


def test_tu_tras_deshacer_y_volver_a_clasificar():
    assert origin_of([(1, "import", None), (2, "user", None), (3, "user", 2), (4, "user", None)]) == "user"


def test_deshacer_devuelve_el_origen_a_la_regla():
    assert origin_of([(1, "import", None), (2, "rule:R", None), (3, "user", None), (4, "user", 3)]) == "rule:R"


def test_solo_importado():
    assert origin_of([(1, "import", None)]) == "import"


def test_origin_event():
    from app.domain.history import origin_event

    assert origin_event([(1, "import", None), (2, "rule:R", None), (3, "user", None), (4, "user", 3)]) == ("rule:R", 2)
    assert origin_event([(1, "import", None)]) == ("import", None)
