import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import httpx
from click.testing import CliRunner
from sisbom_cli.commands import repositorio as ri


class ClassificationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pdf = self.root / "teste.pdf"
        self.pdf.write_bytes(b"%PDF-1.7\nfixture\n%%EOF")
        self.item = dict(
            nome_proposto="Teste",
            tema="Tema",
            arquivo_local=self.pdf.name,
            id_fonte="exemplo",
            sha256=hashlib.sha256(self.pdf.read_bytes()).hexdigest(),
        )

    def test_all_forms_pending_with_mock_storage(self):
        cases = {
            "legislacao": dict(
                data_legislacao="2024-02-29",
                tipo_legislacao="Lei",
                status_legislacao="Vigente",
            ),
            "manual": dict(data_manual="2024-03"),
            "pop_popi": dict(data_pop="2025-07", status_pop="Revogado"),
            "mapeamento": dict(tipo_processo="Finalístico"),
            "producao_academica": dict(
                tipo_trabalho="Monografia", data_trabalho="2024"
            ),
            "revogadas": dict(tipo_original="manual", data_revogacao="2024-01"),
            "planos": {},
            "gestao_riscos": {},
            "competencias": {},
        }
        self.assertEqual(set(cases), set(ri.TYPES))
        for kind, fields in cases.items():
            with self.subTest(kind=kind):
                rows = []

                def handler(req):
                    if req.method == "GET":
                        return httpx.Response(200, content=self.pdf.read_bytes())
                    if str(req.url) == ri.UPLOAD:
                        self.assertIn((kind + "-tema").encode(), req.content)
                        return httpx.Response(
                            200, json={"url": "https://storage.cbm.rn.gov.br/teste.pdf"}
                        )
                    body = json.loads(req.content)
                    if "mutation" in body["query"]:
                        self.assertIn("CreateRepositorio", body["query"])
                        payload = body["variables"]["input"]
                        self.assertEqual(payload["status_doc"], "pendente")
                        self.assertTrue(fields.items() <= payload.items())
                        rows.append(dict(payload, _id="test"))
                        return httpx.Response(
                            200,
                            json={"data": {"CreateRepositorio": {"status": "success"}}},
                        )
                    return httpx.Response(200, json={"data": {"Repositorio": rows}})

                client = ri.RepositoryClient(httpx.MockTransport(handler))
                self.addCleanup(client.close)
                result = ri.register(
                    client,
                    dict(self.item, tipo=kind, **fields),
                    self.root,
                    [],
                    self.root / kind,
                    "Exemplo",
                )
                self.assertTrue(result["confirmado"])
                self.assertEqual(len(rows), 1)

    def test_invalid(self):
        for extra in [
            dict(status_doc="aprovado"),
            dict(obs_curador="teste"),
            dict(tipo="pop_popi", data_pop="2024-13"),
            dict(tipo="legislacao", data_legislacao="2023-02-29"),
            dict(status_pop="Vigente"),
            dict(diretoria_id="x"),
            dict(tipo="producao_academica", data_trabalho="2100"),
            dict(arquivo_local="../outro.pdf"),
        ]:
            with self.subTest(extra=extra), self.assertRaises(RuntimeError):
                ri.validate_item({**self.item, "tipo": "manual", **extra}, self.root)

    def test_offline(self):
        path = self.root / "lote.json"
        args = [
            "preparar",
            str(self.pdf),
            "--nome",
            "Exemplo",
            "--tema",
            "Teste",
            "--tipo",
            "manual",
            "--dest",
            str(path),
        ]
        with patch.object(ri, "RepositoryClient", side_effect=AssertionError):
            run = CliRunner()
            self.assertEqual(run.invoke(ri.repositorio, args).exit_code, 0)
            self.assertNotEqual(run.invoke(ri.repositorio, args).exit_code, 0)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_sector(self):
        with self.assertRaises(RuntimeError):
            ri.check_unit(
                dict(
                    diretoria_id="d", diretoria_nome="D", setor_id="s", setor_nome="S"
                ),
                [dict(diretoria_id="d", diretoria_nome="D", setores=[])],
            )
