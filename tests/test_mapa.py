import json
import unittest
import click
from unittest.mock import patch
from click.testing import CliRunner
from sisbom_cli.cli import cli
from sisbom_cli.mapa import period


class TestMapa(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()
        ctx = self.runner.isolated_filesystem()
        ctx.__enter__()
        self.addCleanup(ctx.__exit__, None, None, None)
        handle = patch("sisbom_cli.mapa.SISBOMClient")
        self.addCleanup(handle.stop)
        c = handle.start().return_value.__enter__.return_value
        c.me.return_value = {"_id": "eu"}
        self.row = dict(
            _id="registro",
            _lotacao="TESTE",
            date="2030-01-01",
            prefixo="VTR",
            status="",
            bo_cad=None,
            str_alteracoes="a",
            str_alteracoes_vtr="b",
        )
        self.writes = []

        def query(doc, variables):
            if doc.startswith("mutation"):
                self.writes.append(variables["input"])
                self.row.update(variables["input"])
                return {
                    "UpdateMapaGuarnicao": {
                        "status": "success",
                        "data": {"_id": "registro"},
                    }
                }
            return {"r": self.row.copy()}

        c.raw_query.side_effect = query

    def invoke(self, body, token=None, action="situacao"):
        with open("in.json", "w") as f:
            json.dump(body, f)
        return self.runner.invoke(
            cli,
            ["mapa", action, "in.json", "--id", "registro"]
            + (["--confirm", token] if token else []),
        )

    def test_preview(self):
        r = self.invoke({"status": "baixada"})
        self.assertEqual(r.exit_code, 0, r.output)
        self.assertFalse(self.writes)

    def test_changed(self):
        b = {"status": "baixada"}
        token = self.invoke(b).output.split()[-1]
        self.row["status"] = "inoperante"
        self.assertNotEqual(self.invoke(b, token).exit_code, 0)
        self.assertFalse(self.writes)

    def test_partial(self):
        b = {"str_alteracoes": "nova"}
        token = self.invoke(b, action="alteracoes").output.split()[-1]
        r = self.invoke(b, token, "alteracoes")
        self.assertIn("Verificado:", r.output)
        self.assertEqual(
            self.writes,
            [dict(_id="registro", str_alteracoes="nova", str_alteracoes_vtr="b")],
        )

    def test_cad(self):
        self.row["bo_cad"] = True
        self.assertIn("CAD marcado", self.invoke({"status": ""}).output)
        self.assertFalse(self.writes)

    def test_invalid(self):
        self.assertNotEqual(self.invoke({"status": "x"}).exit_code, 0)
        self.assertFalse(self.writes)

    def test_period(self):
        with self.assertRaises(click.ClickException):
            period(
                dict(
                    date_start="2030-01-01",
                    date_end="2030-01-01",
                    time_start="12:00",
                    time_end="11:00",
                )
            )
