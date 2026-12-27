# Licensed under the Apache License, Version 2.0 (the "License").
# You may obtain a copy of the License at http://www.apache.org/licenses/LICENSE-2.0

import http.client
import io
import os
import shutil
import tempfile
import unittest

from baidubce.bce_response import BceResponse
from baidubce.exception import BceClientError
from baidubce.services.bos.bos_client import BosClient


class ResponseSocket(object):
    def __init__(self, data):
        self.data = data

    def makefile(self, *args):
        return io.BytesIO(self.data)


class TestDownloadLength(unittest.TestCase):
    def setUp(self):
        directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, directory)
        self.path = os.path.join(directory, 'download')

    def save(self, data, progress=None):
        response = http.client.HTTPResponse(ResponseSocket(data))
        response.begin()
        metadata = BceResponse()
        metadata.set_metadata_from_headers({k.lower(): v for k, v in response.getheaders()})
        try:
            return BosClient._save_body_to_file(response, metadata, self.path, 2, progress)
        finally:
            self.assertTrue(response.isclosed())

    def test_premature_eof_is_not_a_successful_download(self):
        data = b'HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nabc'
        with self.assertRaises(BceClientError):
            self.save(data)
        with self.assertRaises(BceClientError):
            self.save(data, lambda current, total: None)

    def test_partial_content_uses_the_length_of_the_range(self):
        progress = []
        self.assertTrue(self.save(
            b'HTTP/1.1 206 Partial Content\r\nContent-Range: bytes 2-4/8\r\n'
            b'Content-Length: 3\r\n\r\ncde',
            lambda current, total: progress.append((current, total))))
        with open(self.path, 'rb') as result:
            self.assertEqual(result.read(), b'cde')
        self.assertEqual(progress[-1], (3, 3))

    def test_download_without_content_length(self):
        self.assertTrue(self.save(b'HTTP/1.1 200 OK\r\nConnection: close\r\n\r\nabc'))
        with open(self.path, 'rb') as result:
            self.assertEqual(result.read(), b'abc')

    def test_callback_error_closes_response(self):
        def stop(current, total):
            raise RuntimeError('stop')

        with self.assertRaises(RuntimeError):
            self.save(b'HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nabcde', stop)
