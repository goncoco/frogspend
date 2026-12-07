"""Emparejar movimientos con personas por su nombre en el banco (§7.2). Puro, sin BBDD."""
import uuid

from app.domain.people import alias_fits, is_person_like, match_person, normalize_name

JUAN, JUAN2, LUCIA = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()


def test_normalizar_quita_acentos_signos_y_espacios():
    assert normalize_name("  Lucía  PÉREZ-Martín ") == "lucia perez martin"


def test_normalizar_eñe():
    assert normalize_name("Begoña Muñoz") == "begona munoz"


def test_alias_encaja_si_estan_todas_sus_palabras():
    assert alias_fits("juan garcia", "JUAN GARCIA LOPEZ")


def test_alias_no_encaja_si_falta_una_palabra():
    assert not alias_fits("juan garcia", "JUAN LOPEZ")


def test_alias_no_encaja_por_trozos_de_palabra():
    assert not alias_fits("ana", "JUANA PEREZ")


def test_match_unico():
    aliases = [(JUAN, "juan garcia"), (LUCIA, "lucia perez")]
    assert match_person(aliases, "Lucia Perez Martin") == LUCIA


def test_match_dos_personas_no_propone_a_nadie():
    aliases = [(JUAN, "juan"), (JUAN2, "juan garcia")]
    assert match_person(aliases, "JUAN GARCIA LOPEZ") is None


def test_match_misma_persona_con_dos_alias():
    aliases = [(JUAN, "juan"), (JUAN, "juan garcia")]
    assert match_person(aliases, "JUAN GARCIA LOPEZ") == JUAN


def test_match_sin_contraparte():
    assert match_person([(JUAN, "juan")], None) is None


def test_person_like():
    assert is_person_like("BIZUM RECIBIDO")
    assert is_person_like("BIZUM A MARIA LOPEZ, CONCEPTO cena")
    assert is_person_like("TRANSFERENCIA A REVOLUT")
    assert is_person_like("Payment from Juan Garcia")
    assert is_person_like("To Juan Garcia")


def test_no_person_like():
    assert not is_person_like("MERCADONA STA. M")
    assert not is_person_like("Tooling Shop")


def test_transferencia_de_la_api_con_nombre_propone_persona():
    """Revolut por la API escribe «From ANA GARCIA»: lo decide el tipo del banco y que haya nombre (paso 7a)."""
    assert is_person_like("From ANA GARCIA", bank_code="TRANSFER", counterparty="Ana Garcia Lopez")


def test_transferencia_de_la_api_sin_nombre_es_tuya():
    """«To EUR Savings» es un traspaso a tu ahorro: sin nombre del otro lado, no hay persona."""
    assert not is_person_like("To EUR Savings", bank_code="TRANSFER", counterparty=None)


def test_pago_con_tarjeta_de_la_api_con_nombre_no_es_persona():
    assert not is_person_like("MERCADONA VALENCIA", bank_code="CARD_PAYMENT", counterparty="MERCADONA VALENCIA")


def test_bizum_por_texto_aunque_venga_de_la_api():
    assert is_person_like("BIZUM RECIBIDO", bank_code="RCDT", counterparty="PABLO GIL SANZ")


def test_bizum_recibido_de_imagin_por_tipo():
    """El Bizum recibido de imagin trae la nota de quien paga («Cena viernes»): lo marca el adaptador."""
    assert is_person_like("Cena viernes", bank_code="BIZUM", counterparty="PABLO GIL SANZ")
