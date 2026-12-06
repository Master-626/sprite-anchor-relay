# Sprite Anchor Relay｜像素动画锚点交接台

**从待机切到离开，脚底不该因为裁边方式不同而跳一下。** 选择画师指定的脚底或道具锚点，逐帧对照原坐标与归一化结果，再把精灵、播放顺序、帧时长和可恢复的输入交给 Godot。源图不改，也不用在运行时挂逐帧修正脚本。

[English](README.md) · [主页与操作实录](https://master-626.github.io/sprite-anchor-relay/) · [下载工作站](https://github.com/Master-626/sprite-anchor-relay/releases) · [坐标约定与验证](docs/GUIDE.md)

![原创灯笼信使在真实审阅台上的显示](docs/media/cover.png)

### 第一次交接

1. 将 **workstation** 压缩包解到空目录。使用 **Python 3.10 或更新版本（推荐 3.12）**建立并激活虚拟环境，执行 `python -m pip install -r requirements.txt`，再运行 `python serve.py`。打开 **http://127.0.0.1:8767/studio/**。公开主页是展示页，自己的文件只在本地审阅。Pillow 是唯一运行依赖；审阅、导出、校验和恢复无需安装 Godot。
2. 用内置的六帧灯笼信使选择 **foot**，对比左侧原图和右侧归一化画布；从 **idle** 切到 **depart**，逐帧查看倒序动作。切到灯笼对应的切片，看看固定另一处对动作意味着什么。软件不以图像相似度猜测画师意图。
3. 展开坐标表，查看各帧引用的切片键；也可以为单帧明确录入未裁剪画布上的整数坐标。确认映射后导出项目。把导出的 ZIP 解到新目录，用 Godot 4.5.1 打开 `project.godot` 并运行主场景。复用资源时须保留场景中非居中精灵相对父节点的位移。
4. 保留原始项目 ZIP。在恢复面板上传该 ZIP，得到含原始 JSON 和 PNG 的新文件。恢复是对导出**输入字节**的还原，不是从平面图找回分层绘图文档。

### 同一套命令行流程

```sh
python relay.py review --json examples/lantern-courier/courier.json --png examples/lantern-courier/courier.png --slice foot --out review.json
python relay.py build --json examples/lantern-courier/courier.json --png examples/lantern-courier/courier.png --review review.json --out playback.zip
python relay.py verify --project playback.zip
python relay.py restore --project playback.zip --out recovered.zip
```

输出文件应使用新名字，且父目录必须已存在。修正某一帧时给 review 加 `--overrides decisions.json`；文件形如 `{"3":[31,51]}`，索引从零开始。原始输入、选择或修正改变后须重做审阅，JSON 空白字符变化也算输入变化。未决定的锚点会阻止生成项目，不能把不确定的结果交给下游。

**仅校验交接包：** 新增 `verify --project playback.zip`，无需 `--out`，不写入文件。它执行与恢复相同的成员、哈希、审阅映射、Godot 资源和反向裁剪像素检查，成功后打印 `Verified … sha256=…`。校验不运行项目；哈希用于核对收到的 ZIP，不证明作者身份。

**退出码：** 成功为 `0`，参数错误、输入损坏、审阅过期或锚点未决定等拒绝情况为 `2`。其中被阻止的 `review` 仍会写出诊断 JSON，可查看 `blockers` 后重新审阅；其他失败操作不会生成成功的交接或恢复文件。

**容量限制：** 原始 JSON ≤1 MiB、PNG ≤8 MiB；生成的审阅文件和交接元数据各 ≤4 MiB，单独计算。CLI 校验/恢复支持 ≤96 MiB 项目 ZIP，浏览器恢复上限为 16 MiB，较大项目使用 CLI。请保留原始导出 ZIP，Godot 打开后产生的工作目录不应重新打包来代替交接原件。

**自己核对：** 选择 foot 得到 41 × 49 画布、统一锚点 (17,48)。depart 顺序是 5、4、3，分别保持 210、145、95 毫秒。已知答案见 [oracle.json](examples/lantern-courier/oracle.json)。网页实录展示实际审阅操作；独立测试另外使用真实 Godot 读资源。

**看轨迹，而不只看角色：** 原图把当前播放序列中的锚点连起来；对齐后的锚点落在同一点，围巾和灯笼依然有动作。启用静态模式、使用逐帧按钮或拖动进度即可在不播放动画的情况下核对切换。

![Godot Movie Maker 直接输出的场景帧，不是浏览器模拟](docs/media/native-playback.png)

范围为单张未旋转、未缩放、8 位 RGBA 图集与 Aseprite 数组 JSON，不处理多图集、无限范围输入、有限次数标签或原生分层文档。适合资产交接，不替代画图软件或通用导入器。[需求来源](https://github.com/godotengine/godot-proposals/issues/665) · [可选的编辑器导入器](https://github.com/viniciusgerevini/godot-aseprite-wizard)。代码及原创像素画依 [MIT 许可](LICENSE) 提供。

### 开发与验证

在源码检出或 **source** 包中，激活虚拟环境后运行：

```sh
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m pytest -q
```

CI 在 Python 3.10、3.12 上执行全仓库 Ruff 与 pytest，覆盖推送及拉取请求；原有 Godot 4.5.1、真实浏览器和可复现发布包验收继续保留。pytest 与 Ruff 仅用于开发，不增加运行依赖。更多验收命令见上方坐标约定与验证链接。

制作说明：代码和原创程序化像素画使用 AI 辅助制作；示例截图、像素核对和视频均来自实际运行。
