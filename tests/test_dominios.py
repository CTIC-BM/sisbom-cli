import unittest

from sisbom_cli import dominios as dm


class DominiosTests(unittest.TestCase):
    def test_index_scalar_and_list(self):
        index = dm.index_by(
            [
                {"_id": "a", "_militar": "m1", "x": 1},
                {"_id": "b", "_militares": ["m1", "m2"], "x": 2},
            ],
            ["_militares", "_militar"],
        )
        self.assertEqual(len(index["m1"]), 2)
        self.assertEqual(len(index["m2"]), 1)

    def test_dig_value(self):
        row = {"periods": [{"str_ano": "2026", "int_dias": 30}]}
        self.assertEqual(dm.dig_value(row, "periods.str_ano"), "2026")
        self.assertIsNone(dm.dig_value(row, "periods.inexistente"))

    def test_summarize(self):
        rows = [{"a": "1", "b": "2"}, {"a": "3", "b": "4"}, {"a": "5"}, {"a": "6"}]
        self.assertIn("+1", dm.summarize(rows, ["a", "b"]))

    def test_catalogo_offline(self):
        data = dm.DOMINIOS
        self.assertEqual(len(data), len({d["chave"] for d in data}))
        for domain in data:
            self.assertTrue(domain["consulta"])
            self.assertTrue(domain["joins"])

    def test_pausa_nao_zero(self):
        self.assertGreater(dm.PAUSA, 0)
