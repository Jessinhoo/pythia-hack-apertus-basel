"""Spanish/Portuguese number words before "francos" become digits (05.12., "mil francos" was not read)."""
import unittest

from speech.numbers import romance_words_to_digits as r


class RomanceNumbersTest(unittest.TestCase):
    def test_amounts(self):
        self.assertEqual(r("Tengo una factura de mil francos y mi franquicia es de 300 francos."),
                         "Tengo una factura de 1000 francos y mi franquicia es de 300 francos.")
        self.assertEqual(r("una factura de dos mil quinientos francos"), "una factura de 2500 francos")
        self.assertEqual(r("franquicia de trescientos francos"), "franquicia de 300 francos")
        self.assertEqual(r("uma fatura de mil e quinhentos francos"), "uma fatura de 1500 francos")
        self.assertEqual(r("uma fatura de 2 mil francos"), "uma fatura de 2000 francos")

    def test_other_text_unchanged(self):
        for text in ("Hola, ¿cómo funciona la franquicia?", "Pago en francos suizos", "de 1000 francos"):
            self.assertEqual(r(text), text)


if __name__ == "__main__":
    unittest.main()
