import uuid
from datetime import date

from app.pipeline.transfers import TransferCandidate, match_transfers

ACC_A = uuid.uuid4()  # imagin
ACC_B = uuid.uuid4()  # revolut


def _c(account, day, amount):
    return TransferCandidate(id=uuid.uuid4(), account_id=account, booked_at=date(2026, 7, day), amount_eur=amount)


def test_par_exacto_se_empareja():
    neg = _c(ACC_A, 2, -300.0)
    pos = _c(ACC_B, 2, 300.0)
    result = match_transfers([neg, pos, _c(ACC_B, 2, -23.45)])
    assert len(result.matches) == 1
    assert result.matches[0][:2] == (neg.id, pos.id)
    assert not result.ambiguous


def test_ventana_de_tres_dias():
    neg = _c(ACC_A, 1, -100.0)
    pos_dentro = _c(ACC_B, 4, 100.0)   # +3 días: dentro
    result = match_transfers([neg, pos_dentro])
    assert len(result.matches) == 1

    neg2 = _c(ACC_A, 1, -200.0)
    pos_fuera = _c(ACC_B, 5, 200.0)    # +4 días: fuera
    result2 = match_transfers([neg2, pos_fuera])
    assert not result2.matches


def test_misma_cuenta_no_se_empareja():
    result = match_transfers([_c(ACC_A, 2, -50.0), _c(ACC_A, 2, 50.0)])
    assert not result.matches


def test_varios_candidatos_es_dudoso():
    neg = _c(ACC_A, 2, -300.0)
    pos1 = _c(ACC_B, 2, 300.0)
    pos2 = _c(ACC_B, 3, 300.0)
    result = match_transfers([neg, pos1, pos2])
    assert not result.matches
    assert result.ambiguous == {neg.id, pos1.id, pos2.id}


def test_dos_pares_simultaneos():
    n1, p1 = _c(ACC_A, 1, -100.0), _c(ACC_B, 1, 100.0)
    n2, p2 = _c(ACC_A, 5, -100.0), _c(ACC_B, 5, 100.0)
    result = match_transfers([n1, p1, n2, p2])
    # Las ventanas no se solapan (1 vs 5 = 4 días): dos pares limpios
    assert len(result.matches) == 2
    assert not result.ambiguous


def test_bizum_no_es_candidato_a_transferencia():
    from app.pipeline.transfers import is_transfer_candidate

    assert not is_transfer_candidate("BIZUM ENVIADO")
    assert not is_transfer_candidate("Bizum de Juan Perez")
    assert is_transfer_candidate("Revolut**0281*")
    assert is_transfer_candidate("Recarga de *1409")
