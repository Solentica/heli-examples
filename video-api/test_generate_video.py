"""Unit-тесты generate_video.py без сети и без живого ключа."""

from __future__ import annotations

import io
import json
import os
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import requests

# Импорт модуля из той же папки
import generate_video as gv


class TestEstimate(unittest.TestCase):
    def setUp(self) -> None:
        self.env_patch = patch.dict(
            os.environ,
            {
                "HELI_API_KEY": "sk-heli-test",
                "HELI_BASE_URL": "https://getheli.ru/v1",
            },
            clear=False,
        )
        self.env_patch.start()

    def tearDown(self) -> None:
        self.env_patch.stop()

    @patch.object(requests.Session, "post")
    def test_estimate_success(self, mock_post: MagicMock) -> None:
        mock_post.return_value = MagicMock(
            status_code=200,
            text='{"object":"video.estimate"}',
            json=lambda: {
                "object": "video.estimate",
                "model": "pixverse/c1/text-to-video",
                "estimated_cost_rub": 17.5,
                "reserve_rub": 20.0,
                "currency": "RUB",
                "max_cost_rub": 100.0,
                "within_max_cost": True,
            },
        )
        session = requests.Session()
        data = gv.post_estimate(session, {"model": "pixverse/c1/text-to-video", "duration": 5})
        self.assertEqual(data["object"], "video.estimate")
        self.assertTrue(data["within_max_cost"])

    @patch("sys.exit")
    @patch.object(requests.Session, "post")
    def test_generate_aborts_when_within_max_cost_false(
        self, mock_post: MagicMock, mock_exit: MagicMock
    ) -> None:
        estimate_resp = MagicMock(
            status_code=200,
            json=lambda: {
                "object": "video.estimate",
                "model": "pixverse/c1/text-to-video",
                "estimated_cost_rub": 200.0,
                "reserve_rub": 220.0,
                "max_cost_rub": 100.0,
                "within_max_cost": False,
            },
        )
        mock_post.return_value = estimate_resp
        mock_exit.side_effect = SystemExit(1)

        args = MagicMock(
            model="pixverse/c1/text-to-video",
            duration=5,
            resolution=None,
            aspect_ratio=None,
            audio=None,
            max_cost_rub=100.0,
            prompt="test",
            image_url=None,
            poll_interval=1,
            timeout=60,
            out="output.mp4",
            dry_run=False,
            json=False,
        )

        with self.assertRaises(SystemExit):
            gv.cmd_generate(args)
        # Только estimate, без POST /videos
        self.assertEqual(mock_post.call_count, 1)
        mock_exit.assert_called_once_with(1)


class TestGenerateHappyPath(unittest.TestCase):
    def setUp(self) -> None:
        patch.dict(
            os.environ,
            {"HELI_API_KEY": "sk-heli-test", "HELI_BASE_URL": "https://getheli.ru/v1"},
            clear=False,
        ).start()

    @patch.object(gv, "download_content")
    @patch.object(gv, "time")
    @patch.object(requests.Session, "get")
    @patch.object(requests.Session, "post")
    def test_generate_poll_and_download(
        self,
        mock_post: MagicMock,
        mock_get: MagicMock,
        mock_time: MagicMock,
        mock_download: MagicMock,
    ) -> None:
        mock_time.sleep = MagicMock()
        mock_time.monotonic.side_effect = [0.0, 1.0, 2.0, 3.0]

        estimate_body = {
            "object": "video.estimate",
            "model": "pixverse/c1/text-to-video",
            "estimated_cost_rub": 10.0,
            "reserve_rub": 12.0,
            "max_cost_rub": 100.0,
            "within_max_cost": True,
        }
        create_body = {
            "id": "video_test123",
            "object": "video",
            "status": "queued",
        }
        in_progress_body = {"id": "video_test123", "status": "in_progress"}
        completed_body = {
            "id": "video_test123",
            "status": "completed",
            "content_url": "https://getheli.ru/v1/videos/video_test123/content",
        }

        def post_side_effect(url: str, **kwargs: object) -> MagicMock:
            resp = MagicMock()
            if url.endswith("/videos/estimate"):
                resp.status_code = 200
                resp.json = lambda: estimate_body
            elif url.endswith("/videos"):
                resp.status_code = 200
                resp.json = lambda: create_body
            else:
                resp.status_code = 404
            return resp

        mock_post.side_effect = post_side_effect
        mock_get.side_effect = [
            MagicMock(status_code=200, json=lambda: in_progress_body),
            MagicMock(status_code=200, json=lambda: completed_body),
        ]

        args = MagicMock(
            model="pixverse/c1/text-to-video",
            duration=5,
            resolution=None,
            aspect_ratio=None,
            audio=None,
            max_cost_rub=100.0,
            prompt="кот на крыше",
            image_url=None,
            poll_interval=15,
            timeout=600,
            out="output.mp4",
            dry_run=False,
            json=False,
        )

        gv.cmd_generate(args)
        mock_download.assert_called_once()
        call_url = mock_download.call_args[0][1]
        self.assertIn("/content", call_url)


class TestMaxCostExceeded(unittest.TestCase):
    def setUp(self) -> None:
        patch.dict(os.environ, {"HELI_API_KEY": "sk-heli-test"}, clear=False).start()

    @patch("sys.exit")
    @patch.object(requests.Session, "post")
    def test_max_cost_exceeded_on_create(self, mock_post: MagicMock, mock_exit: MagicMock) -> None:
        def post_side_effect(url: str, **kwargs: object) -> MagicMock:
            resp = MagicMock()
            if url.endswith("/videos/estimate"):
                resp.status_code = 200
                resp.json = lambda: {
                    "within_max_cost": True,
                    "estimated_cost_rub": 10,
                    "reserve_rub": 10,
                    "max_cost_rub": 100,
                }
            else:
                resp.status_code = 400
                resp.text = json.dumps(
                    {
                        "error": {
                            "code": "max_cost_exceeded",
                            "reserve_rub": 150,
                            "estimated_cost_rub": 140,
                            "max_cost_rub": 100,
                        }
                    }
                )

                def _json() -> dict:
                    return json.loads(resp.text)

                resp.json = _json
            return resp

        mock_post.side_effect = post_side_effect
        mock_exit.side_effect = SystemExit(1)

        args = MagicMock(
            model="m",
            duration=5,
            resolution=None,
            aspect_ratio=None,
            audio=None,
            max_cost_rub=100.0,
            prompt="x",
            image_url=None,
            poll_interval=1,
            timeout=60,
            out="o.mp4",
            dry_run=False,
            json=False,
        )

        with self.assertRaises(SystemExit):
            gv.cmd_generate(args)
        mock_exit.assert_called()


class TestCancel(unittest.TestCase):
    def setUp(self) -> None:
        patch.dict(os.environ, {"HELI_API_KEY": "sk-heli-test"}, clear=False).start()

    @patch.object(requests.Session, "post")
    def test_cancel_call(self, mock_post: MagicMock) -> None:
        mock_post.return_value = MagicMock(status_code=200, text="{}", json=lambda: {})
        session = requests.Session()
        gv.post_cancel(session, "video_abc")
        called_url = mock_post.call_args[0][0]
        self.assertTrue(called_url.endswith("/videos/video_abc/cancel"))


class TestDownloadAuth(unittest.TestCase):
    def setUp(self) -> None:
        patch.dict(os.environ, {"HELI_API_KEY": "sk-heli-secret"}, clear=False).start()

    @patch.object(requests.Session, "get")
    def test_download_sends_bearer(self, mock_get: MagicMock) -> None:
        mock_resp = MagicMock(status_code=200, iter_content=lambda chunk_size: [b"mp4data"])
        mock_get.return_value.__enter__ = MagicMock(return_value=mock_resp)
        mock_get.return_value.__exit__ = MagicMock(return_value=False)

        out = Path("/tmp/test_video_out.mp4")
        try:
            session = requests.Session()
            gv.download_content(session, "https://getheli.ru/v1/videos/v/content", out)
            headers = mock_get.call_args[1]["headers"]
            self.assertEqual(headers["Authorization"], "Bearer sk-heli-secret")
            self.assertTrue(out.read_bytes() == b"mp4data")
        finally:
            if out.exists():
                out.unlink()


if __name__ == "__main__":
    unittest.main()