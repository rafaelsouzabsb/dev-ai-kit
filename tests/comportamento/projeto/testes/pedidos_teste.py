import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "api"))

from pedidos import total  # noqa: E402


class Total(unittest.TestCase):
    def test_soma_os_itens(self):
        self.assertEqual(total([{"preco": 10, "qtd": 2}, {"preco": 5, "qtd": 1}]), 25)
