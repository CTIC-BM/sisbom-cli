import unittest

from sisbom_cli import bi


class BoletimInternoTests(unittest.TestCase):
    def test_contract(self):
        data = bi.contract()
        self.assertIn("BoletinsInternos", data["consulta"]["nome"])
        self.assertEqual(data["consulta"]["campos"][0], "_id")
        self.assertIn("UpdateBoletimInterno", data["mutacoes"])
        self.assertIn("arquivo", data["upload"]["multipart"])
        self.assertIn("boletim-interno", data["upload"]["url"])

    def test_digest_changes(self):
        a = {"num": "1", "date_ref": "2027-01-01"}
        b = {"num": "2", "date_ref": "2027-01-01"}
        self.assertNotEqual(bi.digest(a), bi.digest(b))
        self.assertEqual(bi.digest(a), bi.digest(dict(a)))
