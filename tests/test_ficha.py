import json
import unittest
from pathlib import Path

from sisbom_cli import ficha


def row(**pessoa):
    base = {
        "_id": "mil-1",
        "str_matricula": "0000001",
        "str_nomecurto": "1º TEN EXEMPLO",
        "lotacao": {"N1": "CB-2", "N2": "3º GBM", "N3": "3ª Cia"},
        "pessoa": {
            "str_nome": "Pessoa Exemplo",
            "str_sexo": "M",
            "str_telefonecelular": "84999998888",
            "str_email": "leo@exemplo.com",
            "endereco": {"str_cidade": "Apodi", "str_uf": "RN"},
        },
    }
    base["pessoa"].update(pessoa)
    return base


class FichaTests(unittest.TestCase):
    def test_dig(self):
        self.assertEqual(ficha.dig(row(), "pessoa.endereco.str_cidade"), "Apodi")
        self.assertIsNone(ficha.dig(row(), "pessoa.endereco.str_cep"))
        self.assertIsNone(ficha.dig(row(), "pessoa.contatos_emergencia.0.str_nome"))

    def test_rules(self):
        self.assertIsNone(ficha.check_value("11 dígitos", "84 99999-8888"))
        self.assertEqual(
            ficha.check_value("11 dígitos", "8400"), "celular deve ter 11 dígitos"
        )
        self.assertEqual(
            ficha.check_value("10 ou 11 dígitos", "1234"),
            "telefone deve ter 10 ou 11 dígitos",
        )
        self.assertEqual(ficha.check_value("AAAA-MM-DD", "03/03/1988"), "data inválida")
        self.assertEqual(
            ficha.check_value("usuário@domínio", "sem arroba"), "e-mail inválido"
        )
        self.assertEqual(ficha.check_value("2 letras", "RN"), None)

    def test_pending(self):
        gaps = ficha.pending(row())
        self.assertIn("Nome social", gaps)
        self.assertNotIn("Nome completo", gaps)

    def test_changes_ignore_equal(self):
        people = [
            {
                "Matrícula": "0000001",
                "Identificador": "mil-1",
                "Nome curto": "1º TEN EXEMPLO",
                "Nome completo": "Pessoa Exemplo",
                "Celular": "84999998888",
            }
        ]
        self.assertEqual(ficha.collect_changes(people, [row()]), [])

    def test_changes_detect_and_validate(self):
        people = [
            {
                "Matrícula": "0000001",
                "Identificador": "mil-1",
                "Nome curto": "1º TEN EXEMPLO",
                "Nome completo": "Pessoa Exemplo",
                "Celular": "84999998888",
                "Cidade": "Mossoró",
            }
        ]
        changes = ficha.collect_changes(people, [row()])
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["campos"][0]["coluna"], "Cidade")
        bad = [
            {
                "Matrícula": "0000001",
                "Identificador": "mil-1",
                "Nome curto": "1º TEN EXEMPLO",
                "Celular": "123",
            }
        ]
        diverg = ficha.collect_changes(bad, [row()])
        self.assertTrue(diverg[0].get("erro"))

    def test_payload(self):
        change = {
            "identificador": "mil-1",
            "campos": [
                {"coluna": "Cidade", "user_input": "str_cidade", "valor": "Mossoró"},
                {
                    "coluna": "Emergência 1 nome",
                    "user_input": "contatos_emergencia",
                    "valor": "Maria",
                },
                {
                    "coluna": "Emergência 1 parentesco",
                    "user_input": "contatos_emergencia",
                    "valor": "Esposa",
                },
                {
                    "coluna": "Emergência 1 telefone",
                    "user_input": "contatos_emergencia",
                    "valor": "(84) 99999-7777",
                },
            ],
        }
        payload = ficha.build_payload(change)
        self.assertEqual(payload["str_cidade"], "Mossoró")
        self.assertEqual(
            payload["contatos_emergencia"],
            [
                {
                    "str_nome": "Maria",
                    "str_parentesco": "Esposa",
                    "str_telefone": "84999997777",
                }
            ],
        )
        self.assertNotIn("str_cpf", payload)

    def test_planilha_roundtrip(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "f.xlsx"
            info = ficha.write_planilha(dest, [row()])
            self.assertEqual(info["militares"], 1)
            self.assertEqual(dest.stat().st_mode & 0o777, 0o600)
            people = ficha.read_planilha(dest)["pessoas"]
            self.assertEqual(people[0]["Matrícula"], "0000001")
            self.assertEqual(people[0]["Cidade"], "Apodi")

    def test_planilha_requires_coleta(self):
        import tempfile

        from openpyxl import Workbook

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "outro.xlsx"
            book = Workbook()
            book.save(path)
            with self.assertRaisesRegex(RuntimeError, "Coleta"):
                ficha.read_planilha(path)

    def test_catalog(self):
        cat = ficha.catalog()
        self.assertEqual(len(cat["campos"]), len(ficha.FIELDS))
        self.assertNotIn("str_cpf", json.dumps(cat))
