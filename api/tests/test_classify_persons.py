"""Clasificar con personas: dividir, pagos de y a personas, nombres del banco (§7.1-7.2)."""
from decimal import Decimal

from sqlalchemy import select

from app.domain import balances as b
from app.models import Allocation, AllocationKind, Category, ClassificationEvent, Person, PersonAlias, TxStatus
from tests import factories as f

D = Decimal


def cat(db, name):
    return db.scalar(select(Category).where(Category.name == name))


def allocs(db, tx):
    rows = db.scalars(select(Allocation).where(Allocation.transaction_id == tx.id)).all()
    return sorted((a.kind.value, a.amount, a.person_id) for a in rows)


def classify(client, tx, **body):
    return client.post(f"/transactions/{tx.id}/classify", json=body)


def split_cena(client, db, t, ana, juan, lucia):
    return classify(client, t, type="expense", category_id=str(cat(db, "Comer fuera").id), allocations=[
        {"kind": "invited", "amount": "20.00", "person_id": str(ana.id)},
        {"kind": "owed", "amount": "20.00", "person_id": str(juan.id)},
        {"kind": "owed", "amount": "20.00", "person_id": str(lucia.id)},
    ])


def test_dividir_escribe_asignaciones(client, db):
    ana, juan, lucia = f.person(db), f.person(db), f.person(db)
    t = f.tx(db, "-80.00")
    res = split_cena(client, db, t, ana, juan, lucia)
    assert res.status_code == 200, res.text
    assert allocs(db, t) == sorted([
        ("mine", D("-20.00"), None), ("invited", D("-20.00"), ana.id),
        ("owed", D("-20.00"), juan.id), ("owed", D("-20.00"), lucia.id),
    ])
    ev = db.scalars(select(ClassificationEvent).where(ClassificationEvent.transaction_id == t.id)).all()[-1]
    assert len(ev.after["allocations"]) == 4
    assert b.balance(db, juan.id) == D("20.00")


def test_bizum_a_persona_sin_categoria(client, db):
    juan = f.person(db)
    t = f.tx(db, "26.66")
    res = classify(client, t, type="income", allocations=[{"kind": "person_payment", "amount": "26.66", "person_id": str(juan.id)}])
    assert res.status_code == 200, res.text
    db.refresh(t)
    assert t.status == TxStatus.classified
    assert t.category_id is None
    assert allocs(db, t) == [("person_payment", D("26.66"), juan.id)]
    assert b.balance(db, juan.id) == D("-26.66")


def test_pago_a_persona_en_gasto(client, db):
    marta = f.person(db)
    t = f.tx(db, "-15.00")
    res = classify(client, t, type="expense", allocations=[{"kind": "person_payment", "amount": "15.00", "person_id": str(marta.id)}])
    assert res.status_code == 200, res.text
    assert b.balance(db, marta.id) == D("15.00")


def test_parte_tuya_en_ingreso_pide_categoria(client, db):
    juan = f.person(db)
    t = f.tx(db, "40.00")
    res = classify(client, t, type="income", allocations=[{"kind": "person_payment", "amount": "30.00", "person_id": str(juan.id)}])
    assert res.status_code == 422
    assert res.json()["detail"] == "Falta la categoría"


def test_persona_nueva_se_crea_al_guardar(client, db):
    t = f.tx(db, "-80.00")
    res = classify(client, t, type="expense", category_id=str(cat(db, "Comer fuera").id),
                   allocations=[{"kind": "owed", "amount": "40.00", "person_name": "  Pablo  "}])
    assert res.status_code == 200, res.text
    pablo = db.scalar(select(Person).where(Person.name == "Pablo"))
    assert res.json()["persons_created"] == [{"id": str(pablo.id), "name": "Pablo"}]
    assert b.balance(db, pablo.id) == D("40.00")


def test_persona_nueva_repetida_422(client, db):
    f.person(db, "Juan")
    t = f.tx(db, "-80.00")
    res = classify(client, t, type="expense", category_id=str(cat(db, "Comer fuera").id),
                   allocations=[{"kind": "owed", "amount": "40.00", "person_name": "juan"}])
    assert res.status_code == 422
    assert res.json()["detail"] == "Ya hay una persona que se llama juan"


def test_persona_inexistente_422(client, db):
    t = f.tx(db, "-80.00")
    res = classify(client, t, type="expense", category_id=str(cat(db, "Comer fuera").id),
                   allocations=[{"kind": "owed", "amount": "40.00", "person_id": "00000000-0000-0000-0000-000000000000"}])
    assert res.status_code == 422
    assert res.json()["detail"] == "Esa persona no existe"


def test_te_pasas_422(client, db):
    juan = f.person(db)
    t = f.tx(db, "-80.00")
    res = classify(client, t, type="expense", category_id=str(cat(db, "Comer fuera").id),
                   allocations=[{"kind": "owed", "amount": "85.00", "person_id": str(juan.id)}])
    assert res.status_code == 422
    assert res.json()["detail"] == "Te pasas 5,00 €: la división suma 85,00 € y el movimiento es de 80,00 €"


def test_tres_decimales_422(client, db):
    juan = f.person(db)
    t = f.tx(db, "-80.00")
    res = classify(client, t, type="expense", category_id=str(cat(db, "Comer fuera").id),
                   allocations=[{"kind": "owed", "amount": "26.666", "person_id": str(juan.id)}])
    assert res.status_code == 422
    assert res.json()["detail"] == "Cada persona va con un importe positivo, con céntimos como mucho"


def test_persona_repetida_422(client, db):
    juan = f.person(db)
    t = f.tx(db, "-80.00")
    row = {"kind": "owed", "amount": "10.00", "person_id": str(juan.id)}
    res = classify(client, t, type="expense", category_id=str(cat(db, "Comer fuera").id), allocations=[row, row])
    assert res.status_code == 422
    assert res.json()["detail"] == "Una persona está dos veces"


def test_owed_en_ingreso_422(client, db):
    juan = f.person(db)
    t = f.tx(db, "40.00")
    res = classify(client, t, type="income", category_id=str(cat(db, "Otros ingresos").id),
                   allocations=[{"kind": "owed", "amount": "10.00", "person_id": str(juan.id)}])
    assert res.status_code == 422
    assert res.json()["detail"] == "En un ingreso las personas solo pueden pagarte"


def test_division_en_movimiento_422(client, db):
    juan = f.person(db)
    t = f.tx(db, "-80.00")
    res = classify(client, t, type="transfer", allocations=[{"kind": "owed", "amount": "10.00", "person_id": str(juan.id)}])
    assert res.status_code == 422
    assert res.json()["detail"] == "Un Movimiento no se reparte con personas"


def test_division_en_devolucion_422(client, db):
    juan = f.person(db)
    t = f.tx(db, "40.00")
    res = classify(client, t, type="income", is_refund=True, category_id=str(cat(db, "Compras").id),
                   allocations=[{"kind": "person_payment", "amount": "10.00", "person_id": str(juan.id)}])
    assert res.status_code == 422
    assert res.json()["detail"] == "Una devolución no se reparte con personas"


def test_division_con_regla_422(client, db):
    juan = f.person(db)
    t = f.tx(db, "-80.00")
    res = classify(client, t, type="expense", category_id=str(cat(db, "Comer fuera").id), rule={},
                   allocations=[{"kind": "owed", "amount": "10.00", "person_id": str(juan.id)}])
    assert res.status_code == 422
    assert res.json()["detail"] == "Una regla no puede repartir con personas"


def test_fila_sin_persona_422(client, db):
    t = f.tx(db, "-80.00")
    res = classify(client, t, type="expense", category_id=str(cat(db, "Comer fuera").id),
                   allocations=[{"kind": "owed", "amount": "10.00"}])
    assert res.status_code == 422
    assert res.json()["detail"] == "Cada fila necesita una persona"


def test_aprende_nombre_del_banco(client, db):
    lucia = f.person(db, "Lucía")
    t = f.tx(db, "26.66", description="BIZUM DE LUCIA PEREZ MARTIN")
    t.counterparty = "Lucia Perez Martin"
    db.flush()
    res = classify(client, t, type="income", allocations=[{"kind": "person_payment", "amount": "26.66", "person_id": str(lucia.id)}])
    assert res.json()["alias_learned"] == "Lucia Perez Martin"
    alias = db.scalar(select(PersonAlias).where(PersonAlias.person_id == lucia.id))
    assert alias.alias_norm == "lucia perez martin"
    assert alias.created_event_id == res.json()["event_id"]


def test_no_aprende_si_ya_encaja_con_otra(client, db):
    juan, otro = f.person(db), f.person(db)
    db.add(PersonAlias(person_id=juan.id, alias="Juan García", alias_norm="juan garcia"))
    t = f.tx(db, "20.00", description="BIZUM DE JUAN GARCIA LOPEZ")
    t.counterparty = "Juan Garcia Lopez"
    db.flush()
    res = classify(client, t, type="income", allocations=[{"kind": "person_payment", "amount": "20.00", "person_id": str(otro.id)}])
    assert res.json()["alias_learned"] is None
    assert db.scalar(select(PersonAlias).where(PersonAlias.person_id == otro.id)) is None


def test_no_aprende_con_dos_personas(client, db):
    juan, lucia = f.person(db), f.person(db)
    t = f.tx(db, "40.00", description="BIZUM DE JUAN GARCIA")
    t.counterparty = "Juan Garcia"
    db.flush()
    res = classify(client, t, type="income", allocations=[
        {"kind": "person_payment", "amount": "20.00", "person_id": str(juan.id)},
        {"kind": "person_payment", "amount": "20.00", "person_id": str(lucia.id)},
    ])
    assert res.status_code == 200, res.text
    assert res.json()["alias_learned"] is None


def test_deshacer_division_restaura_saldos(client, db):
    ana, juan, lucia = f.person(db), f.person(db), f.person(db)
    t = f.tx(db, "-80.00", description="BIZUM A JUAN GARCIA")
    t.counterparty = "Juan Garcia"
    db.flush()
    pay = classify(client, t, type="expense", allocations=[{"kind": "person_payment", "amount": "80.00", "person_id": str(juan.id)}])
    assert pay.json()["alias_learned"] == "Juan Garcia"
    assert client.post(f"/transactions/{t.id}/undo").status_code == 200
    assert allocs(db, t) == [("mine", D("-80.00"), None)]
    assert b.balance(db, juan.id) == D("0")
    assert db.scalar(select(PersonAlias).where(PersonAlias.person_id == juan.id)) is None

    t2 = f.tx(db, "-80.00")
    split_cena(client, db, t2, ana, juan, lucia)
    assert client.post(f"/transactions/{t2.id}/undo").status_code == 200
    assert allocs(db, t2) == [("mine", D("-80.00"), None)]
    assert set(b.balances(db).values()) == {D("0")}


def test_reclasificar_como_movimiento_vuelve_a_mine(client, db):
    juan = f.person(db)
    t = f.tx(db, "-80.00")
    classify(client, t, type="expense", category_id=str(cat(db, "Comer fuera").id),
             allocations=[{"kind": "owed", "amount": "40.00", "person_id": str(juan.id)}])
    res = classify(client, t, type="transfer")
    assert res.status_code == 200, res.text
    assert allocs(db, t) == [("mine", D("-80.00"), None)]
    assert b.balance(db, juan.id) == D("0")
