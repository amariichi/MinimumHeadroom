import hashlib
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from asr_worker import dialogue_model as model


class DialogueModelTests(unittest.TestCase):
    def test_explicit_preparation_fetches_pinned_public_artifact_and_runtime_is_offline(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'synthetic.nemo'
            data = b'artificial checkpoint fixture'
            file.write_bytes(data)
            loader = Mock(return_value=file)
            hub = SimpleNamespace(hf_hub_download=loader)
            with patch.dict(sys.modules, huggingface_hub=hub), patch.object(model, 'SHA256', hashlib.sha256(data).hexdigest()):
                self.assertEqual(model.get_dialogue_model(download=True), file)
                self.assertEqual(model.get_dialogue_model(), file)
            kwargs = dict(repo_id=model.REPO, filename=model.FILENAME, revision=model.REVISION, token=False)
            self.assertEqual(loader.call_count, 2)
            self.assertEqual(loader.call_args_list[0].kwargs, dict(kwargs, local_files_only=False))
            self.assertEqual(loader.call_args_list[1].kwargs, dict(kwargs, local_files_only=True))

    def test_refuses_unverified_cache_and_does_not_retry_using_network(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'synthetic.nemo'
            file.write_bytes(b'wrong digest')
            loader = Mock(return_value=file)
            with patch.dict(sys.modules, huggingface_hub=SimpleNamespace(hf_hub_download=loader)):
                with self.assertRaisesRegex(RuntimeError, 'verified Japanese dialogue model'):
                    model.get_dialogue_model()
                loader.side_effect = FileNotFoundError('synthetic private cache path')
                with self.assertRaisesRegex(RuntimeError, '^Could not obtain the verified Japanese dialogue model\\.$'):
                    model.get_dialogue_model()
            self.assertEqual(loader.call_count, 2)
            self.assertTrue(all(c.kwargs['local_files_only'] for c in loader.call_args_list))


    def test_explicit_preparation_can_retry_corrupt_download_without_credentials(self):
        with tempfile.TemporaryDirectory() as folder:
            bad = Path(folder) / 'bad.nemo'
            good = Path(folder) / 'good.nemo'
            bad.write_bytes(b'wrong digest')
            good.write_bytes(b'artificial repaired checkpoint fixture')
            loader = Mock(side_effect=[bad, good])
            hub = SimpleNamespace(hf_hub_download=loader)
            with patch.dict(sys.modules, huggingface_hub=hub), patch.object(model, 'SHA256', hashlib.sha256(good.read_bytes()).hexdigest()):
                self.assertEqual(model.get_dialogue_model(download=True), good)
            self.assertEqual(loader.call_count, 2)
            self.assertTrue(loader.call_args.kwargs['force_download'])
            self.assertFalse(loader.call_args.kwargs['token'])


if __name__ == '__main__':
    unittest.main()
