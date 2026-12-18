# 在相同的容器网络中发现 Apple TV

这个可选适配与格力空调的发现模块相互独立。仅当 Home Assistant 中输入 Apple TV 的 IP 后仍找不到设备，而 pyatv 单播查询能成功时使用。只影响传入主机地址的 pyatv 扫描，无地址的自动发现仍走原路径。设备必须允许访问，仍需在电视端完成配对。

以下步骤已在 Home Assistant Container 2026.12.2、pyatv 0.18.0 上验证。请在 Compose 目录运行，服务名假定为 `homeassistant`。

## 对比发现路径

将示例 IP 替换为你的 Apple TV。两次测试都会查询同一台设备，不会发起配对。

```sh
docker compose exec -T homeassistant python - 192.168.1.60 <<'PY'
import asyncio, sys
from pyatv import scan
from pyatv.protocols import PROTOCOLS
from zeroconf import IPVersion
from zeroconf.asyncio import AsyncServiceBrowser, AsyncZeroconf

async def compare():
    zc = AsyncZeroconf(ip_version=IPVersion.V4Only)
    types = {k + "." for methods in PROTOCOLS.values() for k in methods.scan()}
    browser = AsyncServiceBrowser(zc.zeroconf, list(types), handlers=[lambda **kwargs: None])
    try:
        for name, shared in [("shared", zc), ("direct", None)]:
            result = await scan(asyncio.get_running_loop(), hosts=[sys.argv[1]],
                                aiozc=shared, timeout=3)
            print(name, len(result))
    finally:
        await browser.async_cancel()
        await zc.async_close()

asyncio.run(compare())
PY
```

如果得到 `shared 0` 和 `direct 1`，继续以下步骤。若两种方式都失败，请先检查地址及路由。

## 生成本地挂载

备份 Compose 配置。下面的命令从当前容器提取原始文件，先核对摘要，再把指定地址的查询交给 pyatv 自带的单播实现。输出文件已存在时会停止。

```sh
docker compose exec -T homeassistant python - <<'PY'
from hashlib import sha256
from pathlib import Path
import pyatv

source = Path(pyatv.__file__).read_bytes()
if sha256(source).hexdigest() != "614b61344d3a4fb17552e5959530068634a40d9b961349cb3e5ce29555f60c49":
    raise SystemExit("Unexpected pyatv source. Check the installed version.")
patched = source.replace(b"    if aiozc:\n", b"    if aiozc and not hosts:\n", 1)
compile(patched, "__init__.py", "exec")
with Path("/config/pyatv-unicast.py").open("xb") as file:
    file.write(patched)
print("Module path:", pyatv.__file__)
PY
```

假定 `./config` 对应容器的 `/config`，且上一步打印的路径与下面一致。将以下只读挂载添加到服务原有的 `volumes` 列表，保留所有其他挂载。

```yaml
      - ./config/pyatv-unicast.py:/usr/local/lib/python3.14/site-packages/pyatv/__init__.py:ro
```

运行 `docker compose config -q` 和 `docker compose up -d --no-deps homeassistant`。这会短暂中断 Home Assistant。重跑对比测试，确认两次调用均返回一台设备。再到「设备与服务 → 添加集成 → Apple TV」输入设备地址。

**回退及升级**  移除该行挂载后重新创建服务。升级前先回退，用新镜像复测，避免旧版本文件覆盖新依赖。生成文件为 [pyatv](https://github.com/postlund/pyatv) 的本地修改副本，遵循上游许可，勿提交到仓库。
