# Winograd 實驗結果

[實驗方法與推導](../../docs/winograd.md)｜[核心面積與估計吞吐](area_rate.png)｜[M1 頻寬比較](bandwidth.png)

在 50 MHz 下，W12 與 U2 的九組系統幀週期相同。W12 將核心面積減少 11.25%，M1 系統面積減少 10.16%，但 M1 估計頻率上限由 110.401 降至 80.625 MHz。W6 與含轉接器的 W4 都比 P9 大。

|資料|內容|
|---|---|
|[core.csv](core.csv)|10 組理想輸入。Tile 為獨立核心，W4 已含重排緩衝|
|[systems.csv](systems.csv)|9 個可接前端的設計 × 3 種模式 × 3 種頻寬。相同 top 共用映射|
|[comparisons.csv](comparisons.csv)|40 筆成對比較。正的 saving_pct 表示面積減少，speedup 大於 1 表示新設計較快|
|[model.json](model.json)、[correctness.csv](correctness.csv)|兩種模型各 1,029 幀、RTL 770 幀，每幀 900 個 INT32 輸出，零誤差|
|[gate_checks.csv](gate_checks.csv)|27 個 24-bit random 閘級案例。另見[原版 gaps 結果](../ablation/gate_checks.csv)|
|[timing.csv](timing.csv)、[reports](reports/)|43 個設計的映射與 STA。用 top 欄對照同名報告，含最差 setup、hold 路徑|
|[manifest.json](manifest.json)|量測時的 Git 基準、輸入檔與工具 SHA-256、版本、排程、種子和參數|

從專案根目錄執行 `python scripts/winograd_study.py --jobs 4` 可重建本目錄的數據與圖表。只驗證模型與 RTL 時使用 `--sim-only`，摘要在 `build/wino_sim/`。不要同時執行兩批測試。

此快照的 commit 指量測時的基準，當時新增檔仍在工作目錄。hashes 記錄量測當下的檔案。提交前僅調整 `scripts/winograd_study.py` 的工具路徑與版本輸出格式，保留量測時的腳本雜湊。其餘輸入檔與結果均已核對。W4 的排程用 0 表示可變延遲與間隔，實測值見 latency 和 ii_hist。
