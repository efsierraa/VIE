from app.security import decode_visit_token, sign_visit


def test_token_valido():
    datos = decode_visit_token(sign_visit("abc-123"))
    assert datos is not None
    assert datos.uuid == "abc-123"


def test_token_alterado():
    token = sign_visit("abc-123")
    # alterar un carácter del medio: el último puede decodificar igual en base64
    alterado = token[:2] + ("X" if token[2] != "X" else "Y") + token[3:]
    assert decode_visit_token(alterado) is None
    assert decode_visit_token("garbage") is None


def test_token_basura():
    assert decode_visit_token("garbage") is None
    assert decode_visit_token("") is None
