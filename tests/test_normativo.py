from comun.normativo import clave_norm, claves_en, expandir


def test_clave_norm():
    assert clave_norm("TuSF ", "1") == "TuSF01"
    assert clave_norm("PES_", "6") == "PES06"
    assert clave_norm("MN", "3") == "Mn03"


def test_expandir_listas():
    assert expandir("TuSF 01, 02, 03 PES_ 01, 02") == ["TuSF01", "TuSF02", "TuSF03", "PES01", "PES02"]


def test_expandir_ignora_estrategias_y_texto():
    assert expandir("AS-E 01, 02, 03 Lo que indica el 14, 15") == []


def test_claves_en_texto_corrido():
    assert claves_en("CRE-G1, CRE-G2, CG-CC12 y ENps01.") == ["CRE-G01", "CRE-G02", "CG-CC12", "ENps01"]
