import unittest
from core.deck_legality import validate_deck
from tests.test_collection import legal

class DeckLegalityTests(unittest.TestCase):
    def setUp(self):
        self.cmd=legal("cmd","Leader","Legendary Creature — Elf","G")
        self.land=legal("forest","Forest","Basic Land — Forest","G")
        self.green=legal("g","Green","Creature — Elf","G")
        self.red=legal("r","Red","Creature","R")
    def test_commander_size_and_copy_color(self):
        self.assertEqual(validate_deck([(self.cmd,"Comandante",1),(self.land,"Mazzo",99)],"Commander")["status"],"legal")
        for size in (98,100):
            self.assertEqual(validate_deck([(self.cmd,"Comandante",1),(self.land,"Mazzo",size)],"Commander")["status"],"illegal")
        self.assertTrue(any("identità" in x for x in validate_deck([(self.cmd,"Comandante",1),(self.land,"Mazzo",98),(self.red,"Mazzo",1)],"Commander")["issues"]))
        self.assertTrue(any("copie" in x for x in validate_deck([(self.cmd,"Comandante",1),(self.land,"Mazzo",97),(self.green,"Mazzo",2)],"Commander")["issues"]))
    def test_banned_unknown_and_maybeboard(self):
        banned={**self.green,"legalities":{"commander":"banned","modern":"banned"}}
        self.assertEqual(validate_deck([(self.cmd,"Comandante",1),(self.land,"Mazzo",98),(banned,"Mazzo",1)],"Commander")["status"],"illegal")
        self.assertEqual(validate_deck([(self.cmd,"Comandante",1),(self.land,"Mazzo",99),(banned,"Maybeboard",1)],"Commander")["status"],"legal")
        unknown={**self.green,"legalities":{}}
        self.assertEqual(validate_deck([(self.cmd,"Comandante",1),(self.land,"Mazzo",98),(unknown,"Mazzo",1)],"Commander")["status"],"unknown")
    def test_modern_size_and_sideboard(self):
        self.assertEqual(validate_deck([(self.land,"Mazzo",60)],"Modern")["status"],"legal")
        self.assertEqual(validate_deck([(self.land,"Mazzo",59)],"Modern")["status"],"illegal")
        self.assertEqual(validate_deck([(self.land,"Mazzo",60),(self.land,"Sideboard",16)],"Modern")["status"],"illegal")
        self.assertEqual(validate_deck([],"Casual")["status"],"unchecked")
