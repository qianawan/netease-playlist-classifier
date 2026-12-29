# 网易云歌单分类器 · NetEase Playlist Classifier

> Classify a large NetEase Cloud Music playlist (e.g. your "liked songs",
> thousands of tracks) by language and genre, export a searchable
> spreadsheet, and batch-create category sub-playlists back in your account.
> Pure Python standard library, no credentials handled by the code.

「我喜欢的音乐」攒了几千首，想按语言 / 曲风拆开听，却发现网页版既不能
批量导出、也不能批量建歌单？这个工具就是为此写的：把整个歌单拉下来，
分批用 LLM 按统一口径分类，生成可筛选的表格和统计，最后生成一段浏览器
控制台脚本，一键在自己账号里建好「分类·流行」「分类·日语」等子歌单，
顺便给已有的歌手歌单补齐遗漏的歌。

![总览](docs/screenshots/overview.png)

## 效果

- 语言分布、曲风分布、语言 × 曲风交叉表，一眼看清自己的口味构成；
- 每首歌一行：歌名 / 歌手 / 专辑 / 语言 / 曲风 / 分类把握 / 年份 / 链接，
  Excel 里可任意筛选；
- 账号里多出一排分类子歌单，歌手歌单自动补缺。

![分类子歌单](docs/screenshots/playlists.png)

![分类表格](docs/screenshots/spreadsheet.png)

## 方法流程

```
歌单 id
  │  fetch_playlist.py
  │  /api/v6/playlist/detail 取全部 trackIds
  │  /api/song/detail/ 每批 200 首取详情（带缓存，可断点续跑）
  ▼
tracks.json（序号 / 歌名 / 歌手 / 专辑 / 年份）
  │  make_batches.py 切成每批约 500 首的 txt
  ▼
batches/batch-XX.txt ──► 任意 LLM + prompts/classify_prompt.md
  │                      （每批独立，可并行；返回 JSON）
  ▼
batches/batch-XX-classified.json
  │  merge_and_export.py 校验（总数、序号不重不漏、取值合法）后合并
  ▼
out/summary.md + out/classified.csv / .xlsx
  │  make_console_script.py
  ▼
build_playlists.js ──► 粘贴到已登录的 music.163.com 控制台运行
                       自动建「分类·xxx」歌单并分批加歌，
                       可选给已有歌手歌单补缺
```

几个踩过的坑，代码里都处理了：

- 老接口 `/api/playlist/detail` 只返回前 1000 首且 `offset` 无效，
  大歌单必须用 `/api/v6/playlist/detail` 先拿全部 `trackIds`；
- `/api/song/detail/` 一批超过约 201 首会**静默截断**，所以每批 200 首；
- 网页版没有批量加歌入口，建歌单又需要登录态 + CSRF，所以最后一步
  生成控制台脚本、在自己已登录的页面里运行——代码不接触任何账号密码
  或 cookie，uid 也是脚本运行时自动获取的。

## 快速开始

需要 Python 3.10+，无第三方依赖（想要 `.xlsx` 导出再 `pip install openpyxl`）。

```bash
# 1. 拉取歌单（id 在歌单页 URL 里：music.163.com/#/playlist?id=XXXX）
python3 fetch_playlist.py <歌单id> --out tracks.json

# 2. 切批
python3 make_batches.py --input tracks.json --outdir batches --size 500

# 3. 把 prompts/classify_prompt.md + 每个 batches/batch-XX.txt 发给任意 LLM，
#    返回的 JSON 存为 batches/batch-XX-classified.json
#    （不想用 LLM 也可以先跑基线：python3 heuristic_classify.py）

# 4. 校验合并 + 导出统计和表格
python3 merge_and_export.py --tracks tracks.json --classified batches --outdir out

# 5. 生成建歌单脚本（默认曲风 + 语言都建；--dimensions genre 只建曲风）
python3 make_console_script.py --tracks tracks.json --classified out/classified.json
```

第 5 步生成的 `build_playlists.js`：在 Chrome 打开已登录的
music.163.com，按 `Cmd+Option+J`（Windows 是 `Ctrl+Shift+J`）打开控制台，
粘贴全部内容回车即可。同名分类歌单已存在会复用，重复运行不会重复建、
不会重复加歌。

想顺便给已有的歌手歌单补缺，准备一个映射文件（歌单名 → 歌手名列表），
格式见 `examples/artist_playlists.example.json`，然后：

```bash
python3 make_console_script.py --artist-playlists artist_playlists.json
```

脚本运行时会先查每个歌手歌单里已有哪些歌，只补缺的。

只想先看格式长什么样，`examples/` 里有 12 首的示例数据，可以直接跑：

```bash
python3 merge_and_export.py --tracks examples/tracks.example.json \
    --classified examples/classified.example.json --outdir /tmp/demo-out
```

## 分类体系

**语言（7 类，按实际演唱语言，不只看歌名文字）**

华语 / 粤语 / 英语 / 日语 / 韩语 / 其他语言 / 纯音乐

日本歌手唱英文歌算英语，无演唱的器乐 / 配乐算纯音乐。

**曲风（11 类，单一主分类）**

流行 / R&B·Soul / 爵士 / 民谣·独立 / 摇滚 / 电子·舞曲 / 说唱·嘻哈 /
古风·国风 / 动漫·游戏·影视OST / 古典·纯音乐 / 其他

同时符合多类时的优先级：

1. 动漫 / 游戏 / 影视原声、主题曲 → `动漫·游戏·影视OST`
2. 华语古风歌手 → `古风·国风`
3. 纯器乐 / 钢琴 / 古典 → `古典·纯音乐`（爵士器乐算爵士）
4. 其余按歌手主要曲风归类

**分类把握**：每首带 `高 / 中 / 低`。冷门独立、翻唱、无演唱信息的
曲目只能按歌手主要语言与歌名推断，会标「低」——表格里筛出来人工
过一遍即可，改完 `classified.json` 重跑第 4、5 步就行。

## 注意事项

- 用的是网易云网页版的**非官方接口**，随时可能变更或失效；请控制
  请求频率（脚本默认带间隔），仅用于整理**自己的**歌单，遵守平台
  服务条款，不要用于批量抓取他人数据或商业用途。
- 分类结果来自 LLM 推断，不是官方标签，个别歌曲可能分错；「分类把握」
  就是为此标注的。
- 你的歌单数据只保存在本地（`tracks.json` 等已被 `.gitignore` 忽略），
  控制台脚本只在你自己的登录页面里运行，不会把数据发到任何第三方。
- 新建的分类歌单默认公开；想设私密，建好后在歌单设置里改即可。

## 文件一览

| 文件 | 作用 |
|---|---|
| `fetch_playlist.py` | 按歌单 id 拉全部歌曲详情（断点续跑） |
| `make_batches.py` | 切成每批约 500 首的 txt 供 LLM 分类 |
| `prompts/classify_prompt.md` | LLM 分类 prompt 模板（口径 + 输出格式） |
| `heuristic_classify.py` | 不用 LLM 的粗分类基线 |
| `merge_and_export.py` | 校验合并、统计、导出 CSV / Excel |
| `make_console_script.py` | 生成浏览器控制台建歌单脚本 |
| `examples/` | 示例数据与歌手歌单映射格式 |

## License

[MIT](LICENSE) © 2026 Wan ([@qianawan](https://github.com/qianawan))
