import json
from contextlib import contextmanager
import io
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs

from app import stand_hf
from app.weights import Reference

SHA = "2" * 64
REVISION = "1" * 40
URL = "https://huggingface.co/owner/model/blob/main/folder/My%20Model.gguf"
FILE = {
    "type": "file", "path": "folder/My Model.gguf", "size": 1234,
    "lfs": {"oid": SHA, "size": 1234},
}
MODEL = {"sha": REVISION, "private": False, "gated": False}


class HuggingFaceReferenceTest(unittest.TestCase):
    def test_resolves_branch_and_pins_metadata_and_download(self):
        with patch.object(stand_hf, "get_json", side_effect=[MODEL, [FILE]]) as get:
            url, reference = stand_hf.public_reference(URL)
        self.assertEqual(url, f"https://huggingface.co/owner/model/resolve/{REVISION}/folder/My%20Model.gguf")
        self.assertEqual(reference, Reference(SHA, 1234))
        self.assertIn("/revision/main?", get.call_args_list[0].args[0])
        path, form = get.call_args_list[1].args
        self.assertEqual(path, f"/api/models/owner/model/paths-info/{REVISION}")
        self.assertEqual(parse_qs(form.decode()), {"paths": ["folder/My Model.gguf"]})

    def test_other_host_uses_manual_reference(self):
        with patch.object(stand_hf, "get_json") as get:
            self.assertIsNone(stand_hf.public_reference("https://example.org/model.gguf"))
        get.assert_not_called()

    def test_rejects_unexpected_hugging_face_paths(self):
        with patch.object(stand_hf, "get_json") as get:
            for url in (URL.replace("https:", "http:"), URL.replace("huggingface.co", "x@huggingface.co"),
                        URL.replace("/folder/", "/%2e%2e/"), URL.replace("/folder/", "/one%2Ftwo/"),
                        URL.replace("/blob/main/", "/tree/main/")):
                with self.subTest(url=url), self.assertRaises(ValueError):
                    stand_hf.public_reference(url)
        get.assert_not_called()

    def test_no_auto_reference_for_gated_model(self):
        with patch.object(stand_hf, "get_json", return_value={**MODEL, "gated": "manual"}) as get:
            with self.assertRaises(ValueError):
                stand_hf.public_reference(URL)
        get.assert_called_once()

    def test_refuses_metadata_for_different_file_or_size(self):
        for file in ({**FILE, "path": "other.gguf"}, {**FILE, "size": 5}, {**FILE, "lfs": None}):
            with self.subTest(file=file), patch.object(stand_hf, "get_json", side_effect=[MODEL, [file]]):
                with self.assertRaises(ValueError):
                    stand_hf.public_reference(URL)

    def test_metadata_redirects_disabled_and_response_bounded(self):
        @contextmanager
        def fake_open(request, deadline, **kwargs):
            self.assertEqual(request.full_url, stand_hf.HOST + "/metadata")
            self.assertFalse(kwargs["redirects"])
            yield io.BytesIO(payload)

        @contextmanager
        def fake_reader(response, deadline):
            yield response.read

        with patch.object(stand_hf, "open_response", fake_open), patch.object(stand_hf, "reader", fake_reader):
            payload = json.dumps(MODEL).encode()
            self.assertEqual(stand_hf.get_json("/metadata"), MODEL)
            payload = b"x" * (stand_hf.META_LIMIT + 1)
            with self.assertRaises(ValueError):
                stand_hf.get_json("/metadata")


if __name__ == "__main__":
    unittest.main()
