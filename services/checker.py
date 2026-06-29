"""代理检测引擎（核心业务逻辑，无 GUI 依赖）。

全协程实现：使用 aiohttp 通过代理请求目标 URL，状态码 200 视为有效。
"""
from __future__ import annotations

import asyncio
from typing import Dict, List, Tuple

import aiohttp

from config import DEFAULT_CONCURRENCY, DEFAULT_TIMEOUT, DEFAULT_TEST_URL


class ProxyCheckerEngine:
    """代理检测引擎。

    输入输出明确，不依赖任何 GUI 组件，可被 pytest 直接测试。
    """

    def __init__(
        self,
        test_url: str = DEFAULT_TEST_URL,
        timeout: int = DEFAULT_TIMEOUT,
        concurrency: int = DEFAULT_CONCURRENCY,
    ) -> None:
        self.test_url = test_url
        self.timeout = timeout
        self.concurrency = max(1, int(concurrency))

    def set_test_url(self, url: str) -> None:
        """动态更新检测目标 URL。"""
        if isinstance(url, str) and url:
            self.test_url = url

    def set_timeout(self, timeout: int) -> None:
        """动态更新超时秒数。"""
        try:
            t = int(timeout)
        except (TypeError, ValueError):
            return
        if t > 0:
            self.timeout = t

    async def check_single(self, ip: str, port: int) -> bool:
        """检测单个代理，返回是否有效。

        通过该代理发起 HTTP GET 请求到 test_url，HTTP 状态码 200 即有效。
        任何异常（超时、连接失败、非 200）均视为无效。
        """
        proxy_url = f"http://{ip}:{port}"
        timeout = aiohttp.ClientTimeout(total=self.timeout)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(self.test_url, proxy=proxy_url) as resp:
                    return resp.status == 200
        except Exception:
            return False

    async def check_single_detail(self, ip: str, port: int) -> Tuple[bool, str]:
        """检测单个代理，返回 (是否有效, 原因描述)。

        原因用于日志输出，如 "状态码 200" / "连接超时"。
        """
        proxy_url = f"http://{ip}:{port}"
        timeout = aiohttp.ClientTimeout(total=self.timeout)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(self.test_url, proxy=proxy_url) as resp:
                    if resp.status == 200:
                        return (True, f"状态码 {resp.status}")
                    return (False, f"状态码 {resp.status}")
        except asyncio.TimeoutError:
            return (False, "连接超时")
        except aiohttp.ClientError as e:
            return (False, f"客户端错误: {type(e).__name__}")
        except Exception as e:
            return (False, f"异常: {type(e).__name__}")

    async def check_batch(
        self, proxies: List[Tuple[str, int]]
    ) -> Dict[Tuple[str, int], bool]:
        """批量检测，返回每个代理的有效性映射。

        使用 asyncio.Semaphore 限制并发，防止资源耗尽。
        """
        if not proxies:
            return {}
        sem = asyncio.Semaphore(self.concurrency)
        results: Dict[Tuple[str, int], bool] = {}

        async def _one(ip: str, port: int) -> None:
            async with sem:
                results[(ip, port)] = await self.check_single(ip, port)

        tasks = [asyncio.create_task(_one(ip, port)) for ip, port in proxies]
        await asyncio.gather(*tasks)
        return results

    async def check_batch_detail(
        self, proxies: List[Tuple[str, int]]
    ) -> Dict[Tuple[str, int], Tuple[bool, str]]:
        """批量检测，返回每个代理的 (有效性, 原因) 映射。"""
        if not proxies:
            return {}
        sem = asyncio.Semaphore(self.concurrency)
        results: Dict[Tuple[str, int], Tuple[bool, str]] = {}

        async def _one(ip: str, port: int) -> None:
            async with sem:
                results[(ip, port)] = await self.check_single_detail(ip, port)

        tasks = [asyncio.create_task(_one(ip, port)) for ip, port in proxies]
        await asyncio.gather(*tasks)
        return results