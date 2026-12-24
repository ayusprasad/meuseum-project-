"""Verify the identity, evidence and retry boundary of saved artifact captions."""

import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from backend.app.knowledge import captions


FOLDER = {
    "folder_id": "CMA-101", "display_name": "Lotus Vase", "cover": "cover",
    "details": json.dumps({"Accession number": "1989.17", "Object type": "Ceramic"}),
}
PROFILE = """MUSEUM COLLECTION PROFILE
CMA-101
CMA-101 / 1989.17
Page 1
Lotus
Vase
The Cleveland Museum of Art
ACCESSION NUMBER
1989.17
DATE
c. 1850
MATERIALS AND TECHNIQUE
glazed earthenware
OBJECT TYPE
Ceramic
COLLECTION
Decorative Art
About the work
This vase may be one of the earliest surviving examples of the costly glazing
technique used by the local potters.
Curator’s note
The plate displayed nearby is a rare example of an older technique used by potters.
"""
PAGE = {"doc_id": "cover", "page": 1, "text": PROFILE}
PLAIN = ("The Lotus Vase is a tall ceramic water vessel painted with rows of open flowers. "
         "It preserves one of the earliest known examples of a local technique for making green glaze.")


class CaptionTests(unittest.TestCase):
    def test_title_accession_and_page_are_preserved(self):
        result = captions.describe(FOLDER, [PAGE])
        self.assertEqual((result["page"], result["doc_id"]), (1, "cover"))
        first, second = result["text"].splitlines()
        self.assertIn("Lotus Vase", first)
        self.assertTrue(second.startswith("This vase may be"))
        self.assertIn(second, result["evidence"])
        self.assertIn(result["evidence"], " ".join(PROFILE.split()))
        self.assertNotIn("plate", result["text"])
        self.assertTrue(24 <= len(result["text"].split()) <= 44)

    def test_ambiguous_or_stale_identity_is_hidden(self):
        for text in [
            PROFILE.replace("CMA-101", "CMA-123"),
            PROFILE.replace("1989.17", "1989.77"),
            PROFILE.replace("Lotus\nVase", "Lotus Vase Replica"),
            PROFILE.replace("Ceramic", "Glass"),
            PROFILE.split("About the work")[0],
            PROFILE.split("About the work")[0] + "Curator’s note\n" + PROFILE.split("Curator’s note\n")[1],
            "A description is not available.",
        ]:
            with self.subTest(text=text):
                self.assertIsNone(captions.describe(FOLDER, [dict(PAGE, text=text)]))
        self.assertIsNone(captions.describe(FOLDER, [dict(PAGE, doc_id="different")]))

    def test_no_new_claim_can_pass_verification(self):
        draft = captions._candidates(FOLDER, [PAGE])[0]
        self.assertIsNone(captions._verify(FOLDER, [PAGE], replace(draft, first="It was made in 1630.")))
        self.assertIsNone(captions._verify(FOLDER, [PAGE], replace(draft, second=draft.second.replace("may be", "is"))))
        self.assertIsNone(captions._verify(FOLDER, [PAGE], replace(draft, page=2)))

    def test_matching_profile_cannot_license_a_note_about_a_different_object(self):
        header = PROFILE.split("About the work")[0]
        for note in (
            "The Copper Vase preserves a rare decorative tradition from the northern regions of the continent.",
            "This large warrior painting was the first great public work by a renowned local master.",
        ):
            with self.subTest(note=note):
                page = dict(PAGE, text=header + "Curator’s note\n" + note)
                self.assertIsNone(captions.describe(FOLDER, [page]))
        note = "This vase depicts a statue that commemorates the local potters who established the town."
        page = dict(PAGE, text=header + "About the work\n" + note)
        self.assertIn(note, captions.describe(FOLDER, [page])["text"])

    def test_untitled_openings_have_verbs_and_materials_read_naturally(self):
        def openings(medium):
            return list(captions._openings("A very long title: " + "word " * 14, {
                "OBJECT TYPE": "Painting", "DATE": "early to mid-1900s",
                "MATERIALS AND TECHNIQUE": medium,
            }))

        self.assertIn("This painting in oil on canvas dates from the early to mid-1900s.", openings("oil on canvas"))
        for text in openings("oil on canvas"):
            self.assertIn(" dates from ", text)
        generated = list(captions._openings("Figure", {
            "OBJECT TYPE": "Sculpture", "DATE": "1600", "MATERIALS AND TECHNIQUE": "bronze with silver inlay",
        }))
        self.assertTrue(any("made of bronze with silver inlay." in line for line in generated))

    def test_exactly_one_alternative_if_verification_fails(self):
        with patch.object(captions, "_verify", return_value=None) as check:
            self.assertIsNone(captions.describe(FOLDER, [PAGE]))
            self.assertEqual(check.call_count, 2)
            self.assertNotEqual(check.call_args_list[0].args[-1], check.call_args_list[1].args[-1])
        verify = captions._verify
        with patch.object(captions, "_verify", side_effect=lambda *args: None if check.call_count == 1 else verify(*args)) as check:
            self.assertIsNotNone(captions.describe(FOLDER, [PAGE]))
            self.assertEqual(check.call_count, 2)

    def test_imageless_exhibit_needs_named_subject_and_significance(self):
        folder = {"display_name": "Lotus Vase", "cover": None}
        page = dict(PAGE, text=PLAIN, page=4)
        result = captions.describe(folder, [page])
        self.assertEqual(result["text"].replace("\n", " "), PLAIN)
        self.assertEqual(result["page"], 4)
        for text in (PLAIN.replace("Lotus Vase", "Blue Vase"), PLAIN.replace("It preserves", "Another vase preserves"),
                     PLAIN.split(". ")[0] + ".", ""):
            self.assertIsNone(captions.describe(folder, [dict(page, text=text)]))
