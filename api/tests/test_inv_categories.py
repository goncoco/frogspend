"""Invariante: como mucho 12 categorías de gasto activas (§6.1). La base arranca con las 12 de la taxonomía."""
from sqlalchemy import select, text

from app.models import MAX_EXPENSE_CATEGORIES, Category, TxType
from tests.dbutil import violates


def _new(db, active=True, kind=TxType.expense):
    c = Category(name=f"Nueva {kind.value} {active}", kind=kind, active=active, position=99)
    db.add(c)
    db.flush()
    return c


def _active_expense(db):
    return db.scalars(select(Category).where(Category.kind == TxType.expense, Category.active)).all()


def test_la_taxonomia_llena_el_tope(db):
    assert len(_active_expense(db)) == MAX_EXPENSE_CATEGORIES == 12


def test_categoria_13_activa_falla(db):
    with violates(db, "12 categorías de gasto"):
        _new(db)


def test_categoria_13_inactiva_pasa(db):
    _new(db, active=False)


def test_activar_la_13_falla(db):
    c = _new(db, active=False)
    with violates(db, "12 categorías de gasto"):
        c.active = True


def test_desactivar_una_y_activar_otra_pasa(db):
    c = _new(db, active=False)
    _active_expense(db)[0].active = False
    c.active = True
    db.flush()


def test_renombrar_con_12_activas_pasa(db):
    _active_expense(db)[0].name = "Supermercado"
    db.flush()


def test_13_de_ingreso_no_cuenta(db):
    _new(db, kind=TxType.income)


# --- Migración 0006: clave fija, color e icono ------------------------------------------------

def _looks(db):
    rows = db.execute(text("SELECT name, key, color, icon FROM categories")).all()
    return {name: (key, color, icon) for name, key, color, icon in rows}


def test_semillas_con_clave(db):
    looks = _looks(db)
    assert looks["Comer fuera"][0] == "comer-fuera"
    assert looks["Otros ingresos"][0] == "otros-ingresos"
    assert len({k for k, _, _ in looks.values()}) == 15


def test_semillas_con_color_e_icono(db):
    looks = _looks(db)
    assert looks["Suscripciones"][1:] == ("violeta", "suscripciones")
    assert looks["Alquiler"][1:] == ("marron", "alquiler")
    assert looks["Nómina"][1:] == ("verde", "nomina")
    assert looks["Otros"][1:] == ("gris", "otros")


def test_una_nueva_sale_gris_con_clave_propia(db):
    c = _new(db, active=False)
    assert c.key.startswith("nueva-") and (c.color, c.icon) == ("gris", "otros")


def test_clave_repetida_falla(db):
    c = _new(db, active=False)
    with violates(db, "categories_key"):
        c.key = "super"


def test_color_desconocido_falla(db):
    with violates(db, "ck_category_color"):
        db.execute(text("UPDATE categories SET color = 'fucsia' WHERE key = 'super'"))


def test_icono_desconocido_falla(db):
    with violates(db, "ck_category_icon"):
        db.execute(text("UPDATE categories SET icon = 'cohete' WHERE key = 'super'"))
