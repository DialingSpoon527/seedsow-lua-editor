"""Offline checks: reports go to a temporary file, not to a USB device or console."""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


typer = module('typer', 'android/android_hid_typer.py')
sheet = module('sheet', 'tools/make_sheet.py')

# US layout by HID usage ID, written out separately from the script's own table.
# Usage 0x32 (non-US #) is unused, so it is a gap here.
PLAIN = 'abcdefghijklmnopqrstuvwxyz1234567890\n\x1b\b\t -=[]\\\0;\'`,./'
SHIFT = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ!@#$%^&*()\n\x1b\b\t _+{}|\0:"~<>?'


def decode(data):
    """Turn raw keyboard reports back into the text a US-layout host would see."""
    if len(data) % 8:
        raise AssertionError('Incomplete keyboard report')
    reports = [data[n:n + 8] for n in range(0, len(data), 8)]
    if any(report != bytes(8) for report in reports[1::2]) or len(reports) % 2:
        raise AssertionError('Every key press must be followed by a release')
    return ''.join((SHIFT if r[0] == 2 else PLAIN)[r[2] - 4] for r in reports[::2])


class AndroidTyper(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        patcher = mock.patch.object(typer.time, 'sleep')
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)

    def session(self, chunks, *answers):
        """Run the prompt loop with scripted answers; return typed text and output."""
        device = self.dir / 'hidg0'
        fd = os.open(device, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
        output = io.StringIO()
        try:
            with mock.patch('builtins.input', side_effect=answers), contextlib.redirect_stdout(output):
                typer.run(fd, [(str(n), text) for n, text in enumerate(chunks, 1)])
        finally:
            os.close(fd)
        return decode(device.read_bytes()), output.getvalue()

    def test_every_printable_ascii_character(self):
        text = ''.join(map(chr, range(32, 127)))
        self.assertEqual(self.session([text], '')[0], text + '\n\n')

    def test_generated_uploader_is_typed_exactly_from_file_or_folder(self):
        _, out = sheet.generate('192.168.100.100', 39000, 20, 21, self.dir / 'build')
        source = (out / 'TYPE_THIS_EXACT.lua').read_text('ascii')
        from_file = typer.load_chunks(str(out / 'ONE_ENTRY_PER_LINE.txt'))
        folder = self.dir / 'chunks'
        folder.mkdir()
        for n, (_, text) in enumerate(from_file, 1):
            (folder / f'{n:03d}.txt').write_bytes(text.encode() + b'\r\n')
        for chunks in (from_file, typer.load_chunks(str(folder))):
            texts = [text for _, text in chunks]
            typed, _ = self.session(texts, *[''] * len(texts))
            self.assertEqual(typed, ''.join(text + '\n\n' for text in texts))
            self.assertEqual(typed.replace('\n', ''), source)

    def test_text_file_beside_the_script_is_the_default(self):
        self.assertEqual(Path(typer.DEFAULT_CHUNKS), ROOT / 'android/ONE_ENTRY_PER_LINE.txt')
        with mock.patch.object(typer.sys, 'argv', ['typer']), \
                mock.patch.object(typer, 'open_device', return_value=os.open(os.devnull, os.O_WRONLY)), \
                mock.patch.object(typer, 'load_chunks', side_effect=ValueError('stop')) as load:
            with self.assertRaisesRegex(SystemExit, 'stop'):
                typer.main()
        load.assert_called_once_with(typer.DEFAULT_CHUNKS)

    def test_only_a_plain_enter_sends(self):
        for answer in ('r', 'x', 'R', 'j', 'j 0', 'j 3', 'j two', 'j 1 2', 'k 2'):
            with self.subTest(answer=answer):
                typed, output = self.session(['one', 'two'], answer, 'q')
                self.assertEqual(typed, '')
                self.assertIn('Nothing sent', output)

    def test_back_and_jump(self):
        typed, _ = self.session(['a', 'b', 'c'], '', 'r', '', 'j 3', '')
        self.assertEqual(typed, 'a\n\na\n\nc\n\n')

    def test_bad_chunks_are_rejected_before_typing(self):
        path = self.dir / 'entries.txt'
        for text in ('good\ncaf\u00e9\n', 'good\n' + 'x' * 33 + '\n', 'good\ta\n', '\n'):
            with self.subTest(text=text):
                path.write_text(text, encoding='utf-8')
                with self.assertRaises(ValueError):
                    typer.load_chunks(str(path))

    def test_interrupted_key_is_released(self):
        self.sleep.side_effect = KeyboardInterrupt
        device = self.dir / 'hidg0'
        fd = os.open(device, os.O_WRONLY | os.O_CREAT)
        try:
            with self.assertRaises(KeyboardInterrupt):
                typer.type_text(fd, 'abc')
        finally:
            os.close(fd)
        self.assertEqual(decode(device.read_bytes()), 'a')

    def test_device_errors_say_what_to_fix(self):
        missing = str(self.dir / 'missing')
        with self.assertRaisesRegex(OSError, 'not found'):
            typer.open_device(missing)
        self.assertFalse(Path(missing).exists())
        ordinary = self.dir / 'ordinary'
        ordinary.touch()
        with self.assertRaisesRegex(OSError, 'ordinary file'):
            typer.open_device(str(ordinary))
        for uid, message in ((10123, 'as root'), (0, 'SELinux')):
            with self.subTest(uid=uid), mock.patch.object(typer.os, 'open', side_effect=PermissionError), \
                    mock.patch.object(typer.os, 'geteuid', return_value=uid, create=True):
                with self.assertRaisesRegex(OSError, message):
                    typer.open_device('/dev/hidg0')


if __name__ == '__main__':
    unittest.main()
