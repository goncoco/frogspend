from pathlib import Path

from app.importing import revolut
from app.importing.base import compute_dedup_hashes

FIXTURE = (Path(__file__).parent / "fixtures" / "revolut_sample.csv").read_bytes()


def _hashes():
    rows = revolut.parse(FIXTURE)
    compute_dedup_hashes("revolut", rows)
    return [r.dedup_hash for r in rows]


def test_reimport_mismo_fichero_produce_mismos_hashes():
    assert _hashes() == _hashes()


def test_movimientos_identicos_mismo_dia_no_colisionan():
    # Dos "Coffee Corner" de -2.50 el 2026-07-01: ordinales distintos → hashes distintos
    hashes = _hashes()
    assert len(hashes) == len(set(hashes))


def test_hash_depende_de_la_cuenta():
    rows_a = revolut.parse(FIXTURE)
    rows_b = revolut.parse(FIXTURE)
    compute_dedup_hashes("revolut", rows_a)
    compute_dedup_hashes("imagin", rows_b)
    assert rows_a[0].dedup_hash != rows_b[0].dedup_hash
