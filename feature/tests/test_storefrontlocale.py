import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import storefrontlocale as locale  # noqa: E402


class StorefrontLocaleTest(unittest.TestCase):
    def test_mapped_sign_words_are_preserved(self):
        self.assertEqual(locale.label("bakery", "FR", local_name="Chez Léa", name="Léa Bakery",
                                      names={"fr": "Boulangerie Léa"}), "Chez Léa")
        self.assertEqual(locale.label("bakery", "FR", name="Léa Bakery",
                                      names={"en": "Léa Bakery", "name:FR": " Boulangerie  Léa "}),
                         "Boulangerie Léa")
        self.assertEqual(locale.label("bakery", "US", name="Cre\u0302pes\nChez Léa", brand="Example"),
                         "Crêpes Chez Léa")
        self.assertEqual(locale.label("supermarket", "DE", brand="ALDI"), "ALDI")

    def test_generic_sign_labels_follow_the_country(self):
        self.assertEqual(locale.label("pharmacy", "fr"), "Pharmacie")
        self.assertEqual(locale.label("townhall", "DE"), "Rathaus")
        self.assertEqual(locale.label("townhall", "BR"), "Prefeitura")
        self.assertEqual(locale.label("hospital", "JP"), "病院")
        self.assertEqual(locale.label("hospital", "EG"), "مستشفى")
        self.assertEqual(locale.label("hospital", "TW"), "醫院")
        self.assertEqual(locale.label("hospital", "CN"), "医院")
        self.assertEqual(locale.label("hospital"), "Hospital")

    def test_mapped_language_can_override_country_default(self):
        self.assertEqual(locale.label("bakery", "CA", language="fr-CA"), "Boulangerie")
        self.assertEqual(locale.label("bakery", "CA", language="fr-CA", names={"fr": "Du Pain"}), "Du Pain")
        self.assertEqual(locale.label("pharmacy", "TW", language="zh"), "藥局")
        self.assertEqual(locale.label("pharmacy", language="zh-TW"), "藥局")
        self.assertEqual(locale.label("hospital", "DE", language="zz"), "Krankenhaus")


if __name__ == "__main__":
    unittest.main()
