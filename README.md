---
title: 背包乱斗 Mod 开发模板
type: norm
updated: 2026-12-27
summary: 创建自己的背包乱斗 Mod，离线打包并通过 GitHub Release 分享
stale: false
---

# 背包乱斗 Mod 开发模板

[创建我的 Mod 仓库](https://github.com/denmouv/bpb_mod_template/generate) · [下载管理器](https://bpb.iotun.com/mods) · [投稿](https://bpb.iotun.com/mods/submit) · [给编程助手的说明](AGENTS.md)

用一份独立的 GDScript，在《背包乱斗》主界面右上角显示三秒问候语。示例使用 Godot 3.6 标准节点，运行时读取玩家本机的原版选项字体。发布包不含游戏素材。适配游戏 **1.1.10**，打包工具仅需 **Python 3.10+**，可以离线使用。

## 从一个可安装的例子开始

1. 在 GitHub 点 **Use this template → Create a new repository**，填入自己的仓库名称。准备公开投稿时，确保其他人能访问你的发布页和下载文件。
2. 克隆新仓库，打开终端，进入包含 `mod.py` 的根目录。
3. 把下方的 `my_first_mod`、`yourname`、显示名换成自己的信息。初始化只运行一次。

```powershell
python mod.py init my_first_mod --author yourname --name "我的第一个 Mod"
python mod.py check
python mod.py pack
```

初始化会更新 `mod.json` 并把示例目录改成你的 Mod ID。最后一条命令生成 **dist/my_first_mod-1.0.0.zip**，终端显示文件大小和 SHA-256。再次打包会更新本地同名产物。

退出游戏，在 Windows 安装器中选择原版游戏目录，导入这个 ZIP 并安装。启动游戏，右上角应出现 **Hello, Backpack Battles!**。在游戏内市场停用或移除对应 Mod，或退出游戏后用安装器恢复原版。若管理器提示原版不匹配，请先核实游戏版本及现有安装状态。

## 在游戏中管理

打开选项，在「制作名单」旁点「Mod 管理器」。左侧第一项为市场，其余为已启用的插件。在脚本里实现 `bpb_configure()` 后，玩家可以在对应项目右侧打开你的设置。参考[更好的隐藏id](https://github.com/denmouv/bpb_mod_better_hide_id)。

模板自带的问候可以即时启停。能安全卸载的插件可实现 `bpb_can_unload()` 和 `bpb_unload()`。前者返回 true 表示本次可停用，后者断开信号、还原改动，并清理不在自己节点下的资源。管理器负责释放入口节点。切换已经载入的脚本版本时按提示重启。每个版本的 Release 附件经审核后才会出现在市场。

## 改成自己的功能

以刚才的 ID 为例，打开 **files/mods/my_first_mod/main.gd**，修改 `label.text` 的问候语。示例使用游戏选项页的描边字体，首次试验建议使用英文。重新打包和安装，即可验证改动。

管理器会把入口脚本挂到主场景下名为 `Mod_my_first_mod` 的独立 Node。`_ready()` 在节点进入场景时执行。示例创建 CanvasLayer 和文字提示，三秒后释放，鼠标点击会穿过文字。添加功能时避免每帧扫描场景，优先使用信号，并在退出时清理自己创建的资源。

| 要修改的内容 | 保存位置与约束 |
| --- | --- |
| 身份 | `id` 以小写字母开头，最多 48 位，仅用小写字母、数字、下划线和短横线。发布后保持稳定。 |
| 介绍 | `label` 是显示名，`author` 写公开署名，`description` 说明实际功能。分别最多 80、80、200 个字符。 |
| 版本 | `version` 为三段数字，例如 `1.0.1`。每次公开更新都要递增版本。 |
| 接入 | 保留 `schema`、`base_game_version`、`conflict_policy` 和初始化生成的 `entrypoint`。`install_order` 范围 0 到 9999，默认 100。 |
| 脚本与资源 | 仅在 `files/mods/<id>/` 下添加有权分发的内容。入口继承 Node，Godot 资源引用使用 `res://mods/<id>/` 前缀。 |
| 许可 | 保留模板的 MIT 声明，补齐自己的署名、许可和依赖说明。发布前将本页改为你的功能、截图、安装、配置和卸载说明。 |

打包器会生成清单里的 `files`、长度和哈希，并用元数据生成面向玩家的 ZIP 内说明。原始仓库文档、测试、工作流和开发工具不会进入安装包。支持小写扩展名 `.gd .txt .cfg .json .csv .tscn .tres .png .webp`，文本使用 UTF-8。文件名用英文字母、数字、短横线、下划线和点。整个 ZIP 最多 256 个文件、16 MiB。不要加入游戏原件、存档、凭据或其他作者的私有文件。

## 可选的名称图标

模板默认只显示名称。想在名称旁显示小图时，将有权使用的图片放在 `files/mods/<id>/icon.png`。例如初始化为 my_first_mod 后，图片应与该目录的 main.gd 同级。请使用小写文件名，PNG 宽、高各为 1 至 256 像素，文件不超过 256 KiB。

仅在 Mod 已启用且加载成功时，游戏内管理器才会在名称旁显示 28 像素的小图。没有图标时保留纯文字。打包器把图片作为普通资源登记在 files 数组，自动生成路径和摘要，无需在 mod.json 中添加字段。运行 `python mod.py check` 可以在打包前检查图片。

## 工坊自动收录

在 `mod.json` 维护 ID、名称、作者、简介和版本。在 `workshop.json` 填写代码许可及权限。默认 MIT 仅适用于你确认按 MIT 授权的内容。联网用 `network`，上传数据还需 `upload`，本机文件读写用 `files`，游戏存档读写用 `save`。如需重启才能卸载，保留 `hot_reload` 为 false。

打包会自动生成 `dist/bpb-mod.json`，包含插件信息和 ZIP 摘要。发布标签后 GitHub Actions 将它和插件 ZIP 一起上传。向工坊提交一次仓库地址即可。每 6 小时检查最新稳定版，通过来源、关键词、摘要与人工审核后展示。已发布标签和附件请勿覆盖，新版本另发新标签。

## 验证与发布

```powershell
python test_template.py
python mod.py check
python mod.py pack --tag v1.0.0
python mod.py check dist/my_first_mod-1.0.0.zip
```

测试覆盖初始化、文件范围、版本和打包一致性。最后一条命令重新构建并逐字节比对当前 ZIP。这些检查不会执行游戏脚本。请另外验证实际加载、重复进入场景、和其他 Mod 共存及卸载后的状态。

提交并推送已测试的代码以后，在准备公开发布时执行以下命令。**推送版本标签会自动发布到你自己的 GitHub Releases。**

```powershell
git tag v1.0.0
git push origin v1.0.0
```

- GitHub Actions 会在普通推送和拉取请求时测试、打包。只有推送版本标签后才会尝试发布。请启用 Actions，允许发布任务写入仓库内容。
- 标签必须与清单版本严格一致。原始模板 ID、未填写作者、测试失败或版本不符都会阻止发布。若版本已经发布，请递增版本再发新标签。
- 在发布页下载名为 **my_first_mod-1.0.0.zip** 的附件，核对摘要并试装。GitHub 自动生成的 **Source code** 归档包含仓库源码，无法直接安装。
- 将 **GitHub 仓库地址**（如 https://github.com/owner/repo ）提交到[背包乱斗工坊](https://bpb.iotun.com/mods/submit)。发布与投稿是两个独立步骤。编程助手可先读[工坊接入说明](https://bpb.iotun.com/llms.txt)。

参考 [GitHub 模板仓库操作](https://docs.github.com/en/repositories/creating-and-managing-repositories/creating-a-repository-from-a-template) 和 [GitHub CLI 发布命令](https://cli.github.com/manual/gh_release_create)。
