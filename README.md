# 这人行不？

给招聘用的小工具：框选或打开 PDF 简历，按你设的岗位标准打 0–100 分，并把人留在本机招聘进展里。

Windows 打成绿色 exe。Mac 打成单机 `.app`：不联机同步，不检查更新，也不用苹果开发者证书签名。打分走你自己配置的 OpenAI 兼容接口。仓库里**不包含**任何模型地址或密钥。

## 能做什么

- `Ctrl+Alt+R` 框选简历，最多连续 8 页；也可以打开 PDF
- 每个岗位一份长期「评分标准」+ 可随时改的「我们的偏好」
- 绿 / 黄标签可记成必备（写成正向短句）；必备没对上是红标签
- 招聘进展：考虑中 / 已约面试 / 面试通过 / 不合适，支持搜索、右键删除、框选批量删除
- 岗位、偏好、进展都存在本机，不上传到这个开源仓库

## 自己跑源码

需要 Windows，Python 3.8+（打包给 Win7 请用 3.8 + PyQt5）。

```bat
python -m pip install -r requirements.txt
copy .env.example .env
```

编辑 `.env`，填入你的接口：

```
ZRXB_API_KEY=你的密钥
ZRXB_BASE_URL=https://api.openai.com/v1
ZRXB_MODEL=你的视觉模型名
```

也可以不写 `.env`，打开软件后到「设置 → 开发者模式」里填写。填写内容只存在本机，不会进 git。Windows 在 `%APPDATA%\ZheRenXingBu\`，Mac 在 `~/Library/Application Support/ZheRenXingBu/`。

Mac 上用 Python 3.10–3.12 跑 `python3 main.py` 就是单机版，设置里没有联机同步和检查更新。

```bat
python main.py
```

## 打包成单个 exe

```powershell
.\build.ps1
```

产物在 `dist\这人行不.exe`。`.py38` 嵌入式环境和 `dist/` 都不会提交。

## Mac 单机版

没有 Mac 时，推到 `main` 会由 GitHub Actions 在 Apple 芯片上打包。到仓库的 Actions 里下载 `zherenxingbu-mac.zip`。本机有 Mac 时也可以自己打，要用 python.org 的 arm64 Python 3.12，不要用 Intel 版。

```bash
bash build_mac.sh
```

产物是 `dist/这人行不-mac.zip`，里面是 `这人行不.app` 和 `先看我.txt`。没有开发者证书，也不会公证。Apple 芯片上脚本会做一次临时签名（`codesign -s -`），只为了系统允许启动，第一次仍要按住 Control 点应用再选「打开」。

框选需要在「系统设置 → 隐私与安全性 → 屏幕录制」里勾选「这人行不」。长图滚动还要在「辅助功能」里勾选。快捷键仍写 `Ctrl+Alt+R`，Mac 上是 Control+Option+R。打分通道在「设置 → 开发者模式」里填，也可以把 `.env` 放在 `.app` 旁边。

## 给同事怎么用

1. 先到「岗位标准」贴 JD、写偏好，点「生成评分标准」
2. 回「打分」，选岗位，快捷键框选或打开 PDF，点打分
3. 人会进「招聘进展」，状态可以改；标不合适时可写一句原因，只更新偏好，不改评分标准

默认快捷键 `Ctrl+Alt+R`，可在设置里改，也可勾选开机启动。

## 配置说明

| 变量 | 作用 |
| --- | --- |
| `ZRXB_API_KEY` | 接口密钥 |
| `ZRXB_BASE_URL` | OpenAI 兼容的 `/v1` 地址 |
| `ZRXB_MODEL` | 能看图的对话模型 |
| `ZRXB_DEV_GATE` | 可选。设置后，「开发者模式」要先对上这句才能改通道 |

不要把 `.env`、`channel.bin`、打好的 exe 里的密钥提交上来。

## License

MIT. See [LICENSE](LICENSE).
