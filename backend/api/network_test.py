# 文件路径: backend/api/network_test.py
import asyncio
import ipaddress
import re
import socket
import time
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from middleware.permission import require_roles
from models.user import User

router = APIRouter(prefix="/api/tools", tags=["tools"])

_HOST_RE = re.compile(r"^[a-zA-Z0-9.\-:]+$")

_BLOCKED_NETWORKS = [
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
]


def success_response(data=None, message="success", code=0):
    return {
        "code": code,
        "message": message,
        "data": data if data is not None else {},
        "timestamp": datetime.now().isoformat(),
    }


class NetworkTestRequest(BaseModel):
    type: str = Field(..., pattern=r"^(ping|tcping)$")
    host: str = Field(..., min_length=1, max_length=253)
    port: int = Field(default=80, ge=1, le=65535)
    count: int = Field(default=4, ge=1, le=10)


def _validate_host(host: str) -> str:
    if not _HOST_RE.match(host):
        raise HTTPException(status_code=400, detail={"code": 40600, "message": "主机名格式不合法"})

    try:
        resolved_ip = socket.gethostbyname(host)
    except socket.gaierror:
        raise HTTPException(status_code=400, detail={"code": 40601, "message": f"无法解析主机名: {host}"})

    try:
        ip_obj = ipaddress.ip_address(resolved_ip)
        for network in _BLOCKED_NETWORKS:
            if ip_obj in network:
                raise HTTPException(status_code=400, detail={"code": 40602, "message": "不允许访问内网地址"})
    except ValueError:
        raise HTTPException(status_code=400, detail={"code": 40603, "message": "IP地址格式不合法"})

    return resolved_ip


async def _do_ping(host: str, count: int) -> dict:
    resolved = _validate_host(host)
    try:
        proc = await asyncio.create_subprocess_exec(
            "ping", "-c", str(count), "-W", "3", resolved,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)
        output = stdout.decode("utf-8", errors="ignore")
        return {
            "success": proc.returncode == 0,
            "host": host,
            "resolved_ip": resolved,
            "output": output,
            "error": stderr.decode("utf-8", errors="ignore") if proc.returncode != 0 else None,
        }
    except asyncio.TimeoutError:
        return {"success": False, "host": host, "resolved_ip": resolved, "output": "", "error": "ping命令执行超时"}
    except FileNotFoundError:
        return {"success": False, "host": host, "resolved_ip": resolved, "output": "", "error": "ping命令不可用"}


async def _do_tcping(host: str, port: int, count: int) -> dict:
    resolved = _validate_host(host)
    results = []

    for i in range(count):
        start = time.perf_counter()
        try:
            _, writer = await asyncio.wait_for(asyncio.open_connection(resolved, port), timeout=5.0)
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            writer.close()
            await writer.wait_closed()
            results.append({"seq": i + 1, "success": True, "latency_ms": latency_ms})
        except (asyncio.TimeoutError, ConnectionRefusedError, OSError) as e:
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            results.append({"seq": i + 1, "success": False, "latency_ms": latency_ms, "error": str(type(e).__name__)})

        if i < count - 1:
            await asyncio.sleep(0.5)

    success_count = sum(1 for r in results if r["success"])
    avg_latency = (
        round(sum(r["latency_ms"] for r in results if r["success"]) / success_count, 2)
        if success_count > 0
        else 0
    )

    return {
        "success": success_count > 0,
        "host": host,
        "resolved_ip": resolved,
        "port": port,
        "total": count,
        "success_count": success_count,
        "fail_count": count - success_count,
        "avg_latency_ms": avg_latency,
        "results": results,
    }


@router.post("/network-test")
async def network_test(
    payload: NetworkTestRequest,
    _: User = Depends(require_roles("admin", "operator")),
):
    if payload.type == "ping":
        result = await _do_ping(payload.host, payload.count)
    else:
        result = await _do_tcping(payload.host, payload.port, payload.count)

    return success_response(result, "测试完成")
