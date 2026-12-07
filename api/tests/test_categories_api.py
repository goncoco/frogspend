"""Ajustes › Categorías (§6.1, paso 6b-2): crear, renombrar, color e icono, reactivar y lo que tiene cada una."""
from datetime import date

from sqlalchemy import select

from app.models import Category, PersonEntryKind, Rule, TxType
from tests import factories as f


def cat(db, name):
    return db.scalar(select(Category).where(Category.name == name))


def grid(db, kind=TxType.expense):
    return [c.name for c in db.scalars(select(Category).where(Category.kind == kind, Category.active).order_by(Category.position))]


def free_one(db):
    """Deja 11 de gasto activas."""
    cat(db, "Regalos").active = False
    db.flush()


def patch(client, c, **body):
    return client.patch(f"/categories/{c.id}", json=body)


# --- Crear ---------------------------------------------------------------------------------------

def test_crear_con_12_activas_falla(client, db):
    res = client.post("/categories", json={"name": "Mascotas", "kind": "expense"})
    assert res.status_code == 422
    assert res.json()["detail"] == "Ya tienes 12 de gasto. Desactiva una para añadir otra."


def test_crear_sale_gris_y_antes_de_otros(client, db):
    free_one(db)
    res = client.post("/categories", json={"name": "  Mascotas   de  casa ", "kind": "expense"})
    assert res.status_code == 200, res.text
    c = db.get(Category, res.json()["id"])
    assert (c.name, c.color, c.icon, c.active) == ("Mascotas de casa", "gris", "otros", True)
    assert c.key.startswith("nueva-")
    assert grid(db)[-2:] == ["Mascotas de casa", "Otros"]


def test_crear_de_ingreso_con_su_icono_y_antes_de_otros_ingresos(client, db):
    res = client.post("/categories", json={"name": "Intereses", "kind": "income"})
    c = db.get(Category, res.json()["id"])
    assert c.icon == "otros-ingresos"
    assert grid(db, TxType.income) == ["Nómina", "Alquiler", "Intereses", "Otros ingresos"]


def test_crear_con_color_e_icono(client, db):
    free_one(db)
    res = client.post("/categories", json={"name": "Mascotas", "kind": "expense", "color": "turquesa", "icon": "huella"})
    c = db.get(Category, res.json()["id"])
    assert (c.color, c.icon) == ("turquesa", "huella")


def test_nombres_que_no_valen(client, db):
    free_one(db)
    for name, msg in [
        ("   ", "Ponle un nombre"),
        ("x" * 21, "Como mucho 20 caracteres"),
        ("movimiento", "«Movimiento» ya existe: es lo que no es gasto ni ingreso"),
        ("súper", "Ya tienes una categoría «Super»"),
        ("COMER FUERA", "Ya tienes una categoría «Comer fuera»"),
        ("regalos", "Ya tienes una categoría «Regalos», desactivada"),
    ]:
        res = client.post("/categories", json={"name": name, "kind": "expense"})
        assert (res.status_code, res.json()["detail"]) == (422, msg), name


def test_color_o_icono_que_no_existe(client, db):
    free_one(db)
    res = client.post("/categories", json={"name": "Mascotas", "kind": "expense", "color": "fucsia"})
    assert (res.status_code, res.json()["detail"]) == (422, "Ese color no existe")
    res = client.post("/categories", json={"name": "Mascotas", "kind": "expense", "icon": "cohete"})
    assert (res.status_code, res.json()["detail"]) == (422, "Ese icono no existe")


# --- Renombrar, color e icono -------------------------------------------------------------------

def test_renombrar(client, db):
    res = patch(client, cat(db, "Super"), name="Supermercado")
    assert res.status_code == 200, res.text
    c = db.scalar(select(Category).where(Category.key == "super"))
    assert (c.name, c.color, c.icon) == ("Supermercado", "verde", "super")


def test_renombrar_cambiando_solo_mayusculas_o_acentos_vale(client, db):
    assert patch(client, cat(db, "Super"), name="SÚPER").status_code == 200
    assert db.scalar(select(Category).where(Category.key == "super")).name == "SÚPER"


def test_renombrar_a_otra_que_existe_falla(client, db):
    res = patch(client, cat(db, "Super"), name="comer fuera")
    assert (res.status_code, res.json()["detail"]) == (422, "Ya tienes una categoría «Comer fuera»")


def test_cambiar_color_e_icono_repitiendo_color(client, db):
    assert patch(client, cat(db, "Super"), color="violeta", icon="huella").status_code == 200
    super_ = cat(db, "Super")
    assert (super_.color, super_.icon) == ("violeta", "huella")
    assert cat(db, "Suscripciones").color == "violeta"


def test_patch_no_desactiva(client, db):
    res = patch(client, cat(db, "Ocio"), active=False)
    assert (res.status_code, res.json()["detail"]) == (422, "Para desactivarla usa Desactivar")


def test_categoria_que_no_existe(client, db):
    assert client.patch("/categories/00000000-0000-0000-0000-000000000000", json={"name": "X"}).status_code == 404


# --- Reactivar ----------------------------------------------------------------------------------

def test_reactivar_con_12_activas_falla_y_no_cambia_nada(client, db):
    free_one(db)
    client.post("/categories", json={"name": "Mascotas", "kind": "expense"})
    res = patch(client, cat(db, "Regalos"), name="Regalitos", active=True)
    assert (res.status_code, res.json()["detail"]) == (422, "Ya tienes 12 de gasto activas. Desactiva otra antes de activar esta.")
    assert cat(db, "Regalos") is not None and not cat(db, "Regalos").active


def test_reactivar(client, db):
    free_one(db)
    assert patch(client, cat(db, "Regalos"), active=True).status_code == 200
    assert cat(db, "Regalos").active


# --- Lo que tiene cada una ----------------------------------------------------------------------

def test_manage_lista_todas_con_su_uso(client, db):
    f.classified_tx(db, "-10.00", "Ocio")
    f.classified_tx(db, "-12.00", "Ocio")
    db.add(Rule(priority=10, matcher={"field": "normalized", "op": "iexact", "value": "CINE"}, category_id=cat(db, "Ocio").id))
    ana = f.person(db, "Ana")
    vivo = f.person_entry(db, ana, PersonEntryKind.paid_for_me, "-8.00", "Ocio")
    anulada = f.person_entry(db, ana, PersonEntryKind.paid_for_me, "-5.00", "Ocio")
    db.add(type(anulada)(person_id=ana.id, kind=anulada.kind, amount=-anulada.amount, category_id=anulada.category_id,
                         date=date(2026, 11, 12), reverts_entry_id=anulada.id))
    free_one(db)
    rows = client.get("/categories/manage").json()
    ocio = next(r for r in rows if r["name"] == "Ocio")
    assert {k: ocio[k] for k in ("key", "color", "icon", "active", "movements", "rules", "entries")} == {
        "key": "ocio", "color": "rosa", "icon": "ocio", "active": True, "movements": 2, "rules": 1, "entries": 1,
    }
    assert vivo is not None
    assert next(r for r in rows if r["name"] == "Regalos")["active"] is False
    assert [r["kind"] for r in rows] == ["expense"] * 12 + ["income"] * 3
