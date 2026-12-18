# Home Assistant 格力空调单播发现

Home Assistant Container 里添加 **Gree Climate** 时，如果局域网广播过不去，界面会显示 “No devices found on the network”。这个工具让内置集成向一台指定的格力空调发送单播发现请求，并核对响应的 IP 和 MAC。配对、状态轮询和控制仍由内置集成负责。

适合容器能直连空调 UDP 7000、广播受限的网络。已验证 Home Assistant Container 2026.12.2、greeclimate 4.3.1。仅支持一台空调，会替换该容器内全部格力广播发现。有多台格力设备时请勿直接使用。

## 准备

- 空调已配网，建议在路由器为它保留 DHCP 地址。地址变化后需重新生成文件。MAC 匹配用于避免选错设备，不能验证通信方身份。
- 需要 Python 3.10+、本机 Docker、已下载的 Home Assistant 官方镜像，以及可维护的 Compose 配置。
- 用与服务相同的镜像标签或摘要。脚本只从本机镜像读取模块，检查版本和 SHA-256，遇到不支持的源码会停止。
- 修改前备份 Compose 配置。以下示例假定服务名为 `homeassistant`，请在 Compose 目录执行，并替换脚本路径和示例值。

## 使用

```sh
python3 /path/to/prepare.py \
  --image ghcr.io/home-assistant/home-assistant:2026.12.2 \
  --ip 192.168.1.50 --mac 02:00:00:00:00:01
```

脚本生成 `gree-local/discovery.py` 并打印一行只读挂载配置。把这一行加到服务原有的 `volumes` 列表里。生成的文件包含本地地址和上游代码，请保存在本地。脚本不会覆盖已有文件，可用 `--output-dir` 指定新目录。

```sh
docker compose config -q
docker compose up -d --no-deps homeassistant
```

在 Home Assistant 打开「设置 → 设备与服务 → 添加集成 → Gree Climate」。检查设备、模式和目标温度。已添加过集成时先等待重启后的发现完成。若空调无法单播响应，请检查访客隔离、容器到局域网的路由和端口访问。

## 升级与回退

升级 Home Assistant 前先移除生成的挂载，再用新镜像重新验证。不要将旧模块挂载到新版本上。移除该挂载并重新运行上面的 Compose 命令即可恢复原生发现。无需删除 Home Assistant 的设备记录。

## 测试

```sh
uv run --no-project --python 3.14 python -m unittest -v
HA_IMAGE=ghcr.io/home-assistant/home-assistant:2026.12.2 \
  uv run --no-project --python 3.14 --with greeclimate==4.3.1 python -m unittest -v
```

第二条命令还会从本地镜像读取真实模块，模拟验证单播目的地址和设备不匹配时的处理。测试不向家电发送指令。

## 许可

本工具采用 [GPL-3.0](LICENSE)。运行时读取的 [greeclimate](https://github.com/cmroche/greeclimate) 源码遵循上游许可证。参阅 [Home Assistant Gree Climate 文档](https://www.home-assistant.io/integrations/gree/)。

## 相关说明

同一容器若还遇到 Apple TV 指定地址发现失败，可单独参考 [pyatv 单播对照与适配](docs/apple-tv.md)。
