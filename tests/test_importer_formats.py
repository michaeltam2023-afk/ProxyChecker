"""测试 parse_file 对三种格式的支持。"""
import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.importer import ProxyImporter
from models.proxy_item import ProxyItem


def test_format_1_plain_text():
    """格式1：纯文本 ip:port"""
    tmp = os.path.join(os.path.dirname(__file__), "_test_plain.txt")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("1.2.3.4:8080\n")
        f.write("\n")  # 空行
        f.write("5.6.7.8:3128\n")
    try:
        importer = ProxyImporter()
        items = importer.parse_file(tmp)
        assert len(items) == 2, f"期望2条，实际{len(items)}"
        assert items[0].ip == "1.2.3.4" and items[0].port == 8080
        assert items[1].ip == "5.6.7.8" and items[1].port == 3128
        assert items[0].province is None
        print("✓ 格式1 纯文本测试通过")
    finally:
        os.remove(tmp)


def test_format_2_json_lines():
    """格式2：JSON Lines（invalid_proxies.txt 格式）"""
    tmp = os.path.join(os.path.dirname(__file__), "_test_jsonl.txt")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write('{"ip": "125.94.173.137", "port": 40037, "obtained_at": "2026-06-30T16:19:49.429304", "expire_time": null, "invalidated_at": "2026-06-30T16:20:33.598112"}\n')
        f.write('{"ip": "10.0.0.1", "port": 80, "province": "北京", "city": "北京", "isp": "联通"}\n')
    try:
        importer = ProxyImporter()
        items = importer.parse_file(tmp)
        assert len(items) == 2, f"期望2条，实际{len(items)}"
        assert items[0].ip == "125.94.173.137" and items[0].port == 40037
        assert items[0].invalidated_at is not None, "invalidated_at 应被解析"
        assert items[1].province == "北京"
        assert items[1].city == "北京"
        assert items[1].isp == "联通"
        print("✓ 格式2 JSON Lines测试通过")
    finally:
        os.remove(tmp)


def test_format_3_server_json():
    """格式3：服务器返回的完整JSON"""
    tmp = os.path.join(os.path.dirname(__file__), "_test_server.txt")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write('''{
    "status": "success",
    "left_time": "",
    "number": 2,
    "data": [{
        "ip": "220.187.201.49",
        "port": 40012,
        "province": "浙江",
        "city": "绍兴",
        "isp": "电信",
        "expire_time": "2026-06-30 21:04:12"
    },{
        "ip": "180.121.188.135",
        "port": 40008,
        "province": "江苏",
        "city": "南通",
        "isp": "电信",
        "expire_time": "2026-06-30 21:04:12"
    }]
}''')
    try:
        importer = ProxyImporter()
        items = importer.parse_file(tmp)
        assert len(items) == 2, f"期望2条，实际{len(items)}"
        assert items[0].ip == "220.187.201.49" and items[0].port == 40012
        assert items[0].province == "浙江"
        assert items[0].city == "绍兴"
        assert items[0].isp == "电信"
        assert items[0].expire_time is not None, "expire_time 应被解析"
        print("✓ 格式3 服务器JSON测试通过")
    finally:
        os.remove(tmp)


def test_proxy_item_serialization():
    """测试 ProxyItem 新字段序列化/反序列化"""
    item = ProxyItem(
        ip="1.2.3.4",
        port=8080,
        province="广东",
        city="深圳",
        isp="移动",
    )
    d = item.to_dict()
    assert d["province"] == "广东"
    assert d["city"] == "深圳"
    assert d["isp"] == "移动"

    item2 = ProxyItem.from_dict(d)
    assert item2 is not None
    assert item2.province == "广东"
    assert item2.city == "深圳"
    assert item2.isp == "移动"
    print("✓ ProxyItem 序列化测试通过")


async def _test_api_error_order_expired():
    """测试 API 返回订单过期错误（status=302）"""
    from unittest.mock import AsyncMock, MagicMock, patch

    error_json = '{ "info":"API订单过期，温馨提示：订单有效期：日期（2026-06-30 21:07:39）,已经过期了！请及时续费或充值。", "status":"302" }'

    mock_resp = AsyncMock()
    mock_resp.status = 200
    mock_resp.text = AsyncMock(return_value=error_json)
    mock_resp.__aenter__ = AsyncMock(return_value=mock_resp)
    mock_resp.__aexit__ = AsyncMock(return_value=None)

    mock_session = MagicMock()
    mock_session.get = MagicMock(return_value=mock_resp)
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)

    with patch("aiohttp.ClientSession", return_value=mock_session):
        importer = ProxyImporter()
        try:
            await importer.fetch_from_api("http://test.com/api")
            assert False, "应抛出 ValueError"
        except ValueError as e:
            assert "API订单过期" in str(e), f"异常信息应包含订单过期提示，实际: {e}"
            print("✓ API 订单过期错误测试通过")


async def _test_api_error_insufficient_proxies():
    """测试 API 返回代理不足错误（status=204）"""
    from unittest.mock import AsyncMock, MagicMock, patch

    error_json = '{ "info":"提取数量大于剩余数量，剩余数量为：64", "status":"204" }'

    mock_resp = AsyncMock()
    mock_resp.status = 200
    mock_resp.text = AsyncMock(return_value=error_json)
    mock_resp.__aenter__ = AsyncMock(return_value=mock_resp)
    mock_resp.__aexit__ = AsyncMock(return_value=None)

    mock_session = MagicMock()
    mock_session.get = MagicMock(return_value=mock_resp)
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)

    with patch("aiohttp.ClientSession", return_value=mock_session):
        importer = ProxyImporter()
        try:
            await importer.fetch_from_api("http://test.com/api")
            assert False, "应抛出 ValueError"
        except ValueError as e:
            assert "提取数量大于剩余数量" in str(e), f"异常信息应包含代理不足提示，实际: {e}"
            print("✓ API 代理不足错误测试通过")


def test_api_error_order_expired():
    """同步包装：测试 API 返回订单过期错误"""
    import asyncio
    asyncio.run(_test_api_error_order_expired())


def test_api_error_insufficient_proxies():
    """同步包装：测试 API 返回代理不足错误"""
    import asyncio
    asyncio.run(_test_api_error_insufficient_proxies())


if __name__ == "__main__":
    test_format_1_plain_text()
    test_format_2_json_lines()
    test_format_3_server_json()
    test_proxy_item_serialization()
    test_api_error_order_expired()
    test_api_error_insufficient_proxies()
    print("\n所有测试通过！")