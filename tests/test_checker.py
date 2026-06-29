"""ProxyCheckerEngine 单元测试。

使用 unittest.mock 模拟 aiohttp 网络请求，不依赖真实网络。
"""
from __future__ import annotations

import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from services.checker import ProxyCheckerEngine


def _run(coro):
    """同步运行协程，使用独立事件循环并在结束后关闭。"""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class TestProxyCheckerEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = ProxyCheckerEngine(
            test_url="http://example.com/get", timeout=3, concurrency=2
        )

    def test_set_test_url(self) -> None:
        self.engine.set_test_url("http://foo/bar")
        self.assertEqual(self.engine.test_url, "http://foo/bar")
        # 空字符串不更新
        self.engine.set_test_url("")
        self.assertEqual(self.engine.test_url, "http://foo/bar")

    def test_set_timeout(self) -> None:
        self.engine.set_timeout(10)
        self.assertEqual(self.engine.timeout, 10)
        # 非法值不更新
        self.engine.set_timeout(-1)
        self.assertEqual(self.engine.timeout, 10)
        self.engine.set_timeout(0)
        self.assertEqual(self.engine.timeout, 10)

    def test_check_single_valid(self) -> None:
        """模拟 200 响应 → 有效。"""
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.__aenter__ = AsyncMock(return_value=mock_resp)
        mock_resp.__aexit__ = AsyncMock(return_value=None)

        mock_session = MagicMock()
        mock_session.get = MagicMock(return_value=mock_resp)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=None)

        with patch("services.checker.aiohttp.ClientSession", return_value=mock_session):
            ok = _run(self.engine.check_single("1.1.1.1", 80))
        self.assertTrue(ok)

    def test_check_single_invalid_status(self) -> None:
        """模拟非 200 响应 → 无效。"""
        mock_resp = MagicMock()
        mock_resp.status = 403
        mock_resp.__aenter__ = AsyncMock(return_value=mock_resp)
        mock_resp.__aexit__ = AsyncMock(return_value=None)

        mock_session = MagicMock()
        mock_session.get = MagicMock(return_value=mock_resp)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=None)

        with patch("services.checker.aiohttp.ClientSession", return_value=mock_session):
            ok = _run(self.engine.check_single("1.1.1.1", 80))
        self.assertFalse(ok)

    def test_check_single_exception(self) -> None:
        """模拟抛异常 → 无效。"""
        mock_session = MagicMock()
        mock_session.get = MagicMock(side_effect=asyncio.TimeoutError)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=None)

        with patch("services.checker.aiohttp.ClientSession", return_value=mock_session):
            ok = _run(self.engine.check_single("1.1.1.1", 80))
        self.assertFalse(ok)

    def test_check_single_detail_reason(self) -> None:
        """check_single_detail 返回原因字符串。"""
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.__aenter__ = AsyncMock(return_value=mock_resp)
        mock_resp.__aexit__ = AsyncMock(return_value=None)

        mock_session = MagicMock()
        mock_session.get = MagicMock(return_value=mock_resp)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=None)

        with patch("services.checker.aiohttp.ClientSession", return_value=mock_session):
            ok, reason = _run(self.engine.check_single_detail("1.1.1.1", 80))
        self.assertTrue(ok)
        self.assertIn("200", reason)

    def test_check_batch_empty(self) -> None:
        result = _run(self.engine.check_batch([]))
        self.assertEqual(result, {})

    def test_check_batch_mixed(self) -> None:
        """批量检测混合结果。"""
        call_count = {"n": 0}

        async def fake_single(ip, port):
            call_count["n"] += 1
            return ip.endswith(".1")  # 以 .1 结尾视为有效

        with patch.object(self.engine, "check_single", side_effect=fake_single):
            result = _run(
                self.engine.check_batch(
                    [("1.1.1.1", 80), ("2.2.2.2", 80), ("3.3.3.1", 80)]
                )
            )
        self.assertEqual(call_count["n"], 3)
        self.assertTrue(result[("1.1.1.1", 80)])
        self.assertFalse(result[("2.2.2.2", 80)])
        self.assertTrue(result[("3.3.3.1", 80)])

    def test_check_batch_detail(self) -> None:
        async def fake_detail(ip, port):
            return (True, "ok") if ip == "1.1.1.1" else (False, "timeout")

        with patch.object(self.engine, "check_single_detail", side_effect=fake_detail):
            result = _run(
                self.engine.check_batch_detail([("1.1.1.1", 80), ("2.2.2.2", 80)])
            )
        self.assertEqual(result[("1.1.1.1", 80)], (True, "ok"))
        self.assertEqual(result[("2.2.2.2", 80)], (False, "timeout"))


if __name__ == "__main__":
    unittest.main()