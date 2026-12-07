"""Datos inventados para probar el Inicio y el Historial en el entorno de dev (pasos 5 y 6a).

    docker compose -p finanzas-dev run --rm -v ./api:/srv/api api python -m tests.devdata [base_url]

Genera un CSV de Revolut de 2025-01-01 a hoy, lo importa y lo clasifica por la API, como
lo haría el usuario (regla 4: una sola ruta de escritura). Deja sin clasificar un movimiento de
cada uno de los siete últimos días. Se niega a correr si la base ya tiene movimientos:
nunca toca una base con datos, y en particular nunca la de producción.
"""
import os
import random
import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx

HEADER = "Type,Product,Started Date,Completed Date,Description,Amount,Fee,Currency,State,Balance"

# comercio → (categoría, probabilidad diaria, mínimo, máximo)
DAILY = {
    "Mercadona": ("Super", 0.25, 14, 78),
    "Bar La Esquina": ("Comer fuera", 0.28, 9, 46),
    "Cines Yelmo": ("Ocio", 0.12, 8, 40),
    "Repsol": ("Coche", 0.08, 35, 70),
    "Metro de Madrid": ("Transporte", 0.18, 3, 18),
    "Amazon": ("Compras", 0.06, 12, 90),
    "Farmacia Sol": ("Salud", 0.03, 6, 40),
    "Fnac": ("Regalos", 0.025, 15, 60),
    "Ferreteria Paco": ("Otros", 0.03, 4, 30),
}
# (fecha, comercio, importe, categoría, excepcional, devolución)
ONE_OFF = [
    ("2025-04-12", "Taller Neumaticos Norte", -480.00, "Coche", True, False),
    ("2025-07-02", "Hotel Playa", -620.00, "Viajes", False, False),
    ("2025-12-19", "El Corte Ingles", -210.00, "Regalos", False, False),
    ("2026-02-16", "Clinica Dental Sonrisa", -350.00, "Salud", True, False),
    ("2026-03-09", "Taller Neumaticos Norte", -520.00, "Coche", True, False),
    ("2026-06-14", "Apple Store", -899.00, "Compras", True, False),
    ("2026-10-08", "Hotel Lisboa", -300.00, "Viajes", False, False),
    ("2026-10-08", "TAP Air Portugal", -180.00, "Viajes", False, False),
    ("2026-10-15", "Payment from Marta Ruiz viaje", 200.00, "Viajes", False, True),  # criterio 5
    ("2026-10-20", "Amazon devolucion", 24.00, "Compras", False, True),
    ("2026-11-02", "Comunidad Calle Mayor derrama", -310.00, "Piso", True, False),
]
DINNER = ("2026-11-01", "Restaurante La Plaza", -80.00)  # dividida: Juan te debe 40


def rows(today: date) -> list[tuple[datetime, str, float, dict]]:
    """(momento, comercio, importe, cómo clasificarlo). Misma semilla siempre."""
    rnd = random.Random(7)
    out = []
    day = date(2025, 1, 1)
    while day <= today:
        for name, (cat, p, lo, hi) in DAILY.items():
            if rnd.random() < p:
                out.append((day, name, -round(rnd.uniform(lo, hi), 2), {"type": "expense", "category": cat}))
        if day.day == 3:
            out.append((day, "Netflix.com", -12.99, {"type": "expense", "category": "Suscripciones"}))
            out.append((day, "Spotify", -5.99, {"type": "expense", "category": "Suscripciones"}))
        if day.day == 5:
            out.append((day, "Payment from Inquilino Calle Luna", 650.00, {"type": "income", "category": "Alquiler"}))
        if day.day == 10:
            out.append((day, "Comunidad Calle Mayor", -65.00, {"type": "expense", "category": "Piso"}))
        if day.day == 15:
            out.append((day, "To EUR Savings", -100.00, {"type": "transfer"}))
        if day.day == 28:
            out.append((day, "Payment from Empresa SL nomina", 2150.00, {"type": "income", "category": "Nómina"}))
        day += timedelta(days=1)
    for iso, name, amount, cat, exceptional, refund in ONE_OFF:
        kind = "income" if refund else "expense"
        out.append((date.fromisoformat(iso), name, amount,
                    {"type": kind, "category": cat, "is_exceptional": exceptional, "is_refund": refund}))
    iso, name, amount = DINNER
    out.append((date.fromisoformat(iso), name, amount, {"type": "expense", "category": "Comer fuera",
                "allocations": [{"kind": "owed", "amount": "40.00", "person_name": "Juan"}]}))
    out.sort(key=lambda r: r[0])
    # Hora distinta para cada uno: dos compras iguales el mismo día no son el mismo movimiento
    return [(datetime.combine(d, datetime.min.time()) + timedelta(hours=9, minutes=7 * i % 600), n, a, c)
            for i, (d, n, a, c) in enumerate(out)]


def csv(data: list) -> bytes:
    lines, balance = [HEADER], 5000.0
    for when, name, amount, _ in data:
        balance += amount
        stamp = when.strftime("%Y-%m-%d %H:%M:%S")
        kind = "TOPUP" if amount > 0 else "TRANSFER" if name.startswith("To ") else "CARD_PAYMENT"
        lines.append(f"{kind},Current,{stamp},{stamp},{name},{amount:.2f},0.00,EUR,COMPLETED,{balance:.2f}")
    return ("\n".join(lines) + "\n").encode()


def main() -> int:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://api:8000"
    api = httpx.Client(base_url=base, headers={"X-API-Token": os.environ["API_TOKEN"]}, timeout=60)
    if api.get("/transactions", params={"limit": 1}).json():
        print("La base no está vacía: devdata solo corre sobre una base recién creada", file=sys.stderr)
        return 1

    today = datetime.now(timezone.utc).astimezone(ZoneInfo("Europe/Madrid")).date()
    data = rows(today)
    plan = {(w.date().isoformat(), n, f"{a:.2f}"): c for w, n, a, c in data}
    res = api.post("/import", files={"file": ("devdata_revolut.csv", csv(data), "text/csv")})
    res.raise_for_status()
    cats = {c["name"]: c["id"] for c in api.get("/categories").json()}
    # Una regla exacta (6b-1), para que el Historial tenga movimientos «por regla». Se crea
    # después de importar porque el concepto tiene que estar en algún movimiento
    rule = api.post("/rules", json={"concept": "NETFLIX.COM", "amount": None, "category_id": cats["Suscripciones"]})
    rule.raise_for_status()
    api.post(f"/rules/{rule.json()['id']}/apply-pending").raise_for_status()

    skip_days = {(today - timedelta(days=i)).isoformat() for i in range(7)}
    skipped: set[str] = set()
    done = 0
    while True:
        pending = [t for t in api.get("/review/pending", params={"limit": 1000}).json() if t["id"] not in skipped]
        if not pending:
            break
        for t in pending:
            if t["booked_at"] in skip_days:
                skip_days.discard(t["booked_at"])
                skipped.add(t["id"])
                continue
            how = dict(plan[(t["booked_at"], t["description_raw"], f"{float(t['amount_eur']):.2f}")])
            if "category" in how:
                how["category_id"] = cats[how.pop("category")]
            api.post(f"/transactions/{t['id']}/classify", json=how).raise_for_status()
            done += 1
    # Y una línea de tiempo con cambios: la cena pasa a Ocio sin perder la división, y se deshace
    dinner = api.get("/history", params={"q": "Restaurante La Plaza"}).json()["items"][0]
    keep = [{"kind": p["kind"], "amount": p["amount"], "person_id": p["id"]} for p in dinner["state"]["persons"]]
    api.post(f"/transactions/{dinner['id']}/classify",
             json={"type": "expense", "category_id": cats["Ocio"], "allocations": keep}).raise_for_status()
    api.post(f"/transactions/{dinner['id']}/undo").raise_for_status()
    print(f"{len(data)} importados, {done} clasificados, {len(skipped)} pendientes, regla NETFLIX y la cena reclasificada y deshecha")
    return 0


if __name__ == "__main__":
    sys.exit(main())
