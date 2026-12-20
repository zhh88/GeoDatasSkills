# GeoDatasSkills 教程作品集（00–04）

> 真实运行数据面板 × UE 真实资产场景。  
> 00 为先导片；01–04 为 16 秒微教程（每集 4 个阶段 × 4 秒，1280×720 / 30fps）。

## 先导片 00 · 数据轨道

[![先导片：track + UE StarterContent 资产在 PIE 中真实渲染](assets/demo-ue-pilot-poster.png)](assets/demo-ue-pilot.mp4)

- ▶ [观看先导片 MP4（4s）](assets/demo-ue-pilot.mp4)
- agentViewer Work：`work-20261220-175605-8afdef`
- 本地作品页：`http://127.0.0.1:8777/s/work-20261220-175605-8afdef`（需 agentViewer 服务运行）
- 画面：agentViewer `track` 模板 + UE 5.4 项目 StarterContent 资产（`SM_Bush` / `SM_Rock` / `SM_Statue` / `Pillar_50x500`）；UE PIE 渲染 120 帧，`assert_motion`、`assert_artifact` 均通过。

## 系列 01–04

| | |
|---|---|
| **01 · 5 分钟把 CSV 接入统一模型**<br>[![01](assets/tutorial-01.png)](assets/tutorial-01.mp4)<br>▶ [MP4（16s）](assets/tutorial-01.mp4) · `work-20261220-183142-478e47`<br>看数据：inspect → plan → apply → validate，3 个对象、6 个模态绑定 | **02 · 七种空间格式，一张表收进来**<br>[![02](assets/tutorial-02.png)](assets/tutorial-02.mp4)<br>▶ [MP4（16s）](assets/tutorial-02.mp4) · `work-20261220-183142-5d75ca`<br>看数据：GeoPackage / GeoTIFF / LAS·LAZ / Shapefile / KML·KMZ / 轨迹 |
| **03 · Agent 只提规则，引擎才动数据**<br>[![03](assets/tutorial-03.png)](assets/tutorial-03.mp4)<br>▶ [MP4（16s）](assets/tutorial-03.mp4) · `work-20261220-183142-7f85af`<br>看数据：`needs_confirmation=["crs"]`、批处理 4 源 → applied 3 / needs_review 1、workflow 6 questions | **04 · 可复现交付：同输入，同哈希**<br>[![04](assets/tutorial-04.png)](assets/tutorial-04.mp4)<br>▶ [MP4（16s）](assets/tutorial-04.mp4) · `work-20261220-183142-276b4d`<br>看数据：manifest 的 input/rules/engine/output 哈希、validate、110 tests、24/24 golden + mapping 56/56 |

每集的本地 agentViewer 作品页为 `http://127.0.0.1:8777/s/<workId>`（需 agentViewer 服务运行）。作品 ID 也记录在 [docs/tutorial-works.json](tutorial-works.json)。

## 每集的数据来自哪里（全部为真实输出）

| 集 | 数据来源（GeoDatasSkills 真实运行） |
|---|---|
| 00 | UE 5.4 PIE 实拍（`track` 模板 + StarterContent 资产），无数据面板 |
| 01 | `examples/sample_points.csv` → `outputs/walkthrough/points-job/dataset.json`、`manifest.json`、`plan_rules` 输出。面板数字：3 records、9 roles mapped、x=lng/y=lat 0.95、3 objects valid 3/3、6 modalities、attributes 9/object、categories risk-area×2 / normal-area×1 |
| 02 | `sample_points.gpkg`（3 point）、`sample_grid.tif`（1 polygon footprint）、`sample_cloud.las/.laz`（各 1 point-cloud）、`sample_points.shp`（3 point）、`sample_polygons.shp`（1 polygon）、`sample_places.kml/.kmz`（各 4，4 种几何）、`sample_trajectory.json`（1 trajectory，3 points）、`sample_cloud.las` 的 classification {2:3, 5:2} |
| 03 | 无 CRS 的 `plan_rules("examples/sample_points.csv")` → `needs_confirmation: ["crs"]`；`outputs/walkthrough/batch/batch_report.json` → 4 sources / applied 3 / needs_review 1；DSH workflow 复核 → 2 reviewed / 0 failed / 6 aggregated questions |
| 04 | `outputs/walkthrough/points-job/manifest.json`：input sha256 `733d9e26…`、rules sha256 `37d04887…`、engine `geodataskills 0.12.0`、output sha256 `5b382246…`；`validate_dataset_dict` → valid true、object_count 3、invalid_count 0、schema 1.2、manifest hash match；110 tests + 32 subtests；24/24 golden + mapping 56/56 |

> 注意：UE 片段是**通用 3D 资产生成的视觉背景**，数据面板才是真正的 GeoDatasSkills 输出叠层；agentViewer 的 `points/pointcloud` IR 仍是预留，不代表它渲染了真实点云几何。

## 复现

```bash
python examples/demo_walkthrough.py      # 真实运行，生成 outputs/walkthrough
python examples/make_demo_visuals.py     # 地图 / 流程图 / report 截图 / 13s 总览视频
python examples/make_tutorial_series.py  # 01–04 集（UE 片段 + 真实数据面板）
```

`examples/make_tutorial_series.py` 以 [assets/demo-ue-pilot.mp4](assets/demo-ue-pilot.mp4) 为背景，读取真实 `dataset/manifest/plan/batch` 输出生成每帧半透明数据面板与字幕；面板中的数字全部来自本次运行（不是手填的占位数字）。视频生成依赖 Pillow + ffmpeg + 中文字体。

对应可执行教程：[docs/DEMO.md](DEMO.md)。
