from app.pipeline import normalize


def test_limpia_prefijos_bancarios():
    assert normalize.clean_description("COMPRA TARJ. MERCADONA  VALENCIA") == "MERCADONA VALENCIA"
    assert normalize.clean_description("RECIBO DE ENDESA ENERGIA") == "ENDESA ENERGIA"


def test_counterparty_bizum():
    assert normalize.extract_counterparty("BIZUM DE JUAN PEREZ GARCIA") == "Juan Perez Garcia"
    assert normalize.extract_counterparty("BIZUM A MARIA LOPEZ, CONCEPTO cena") == "Maria Lopez"
    assert normalize.is_bizum("Bizum de Juan")


def test_counterparty_transferencia():
    assert normalize.extract_counterparty("TRANSFERENCIA DE ACME CORP SL") == "Acme Corp Sl"


def test_sin_counterparty():
    assert normalize.extract_counterparty("MERCADONA VALENCIA") is None
    assert not normalize.is_bizum("MERCADONA")


def test_concept_of():
    from app.pipeline.normalize import concept_of

    assert concept_of("COMPRA TARJ. MERCADONA  sta. m") == "MERCADONA STA. M"
    assert concept_of("MERCADONA STA. M") == "MERCADONA STA. M"
