# Evaluation 評估方法

全部架構共用[規格](specification.md)、測資、元件庫和合成條件。前五節以 [P9 快照](../results/summary.csv) 介紹讀法。第六節記錄[整套實驗](ablation.md)的量測與限制。

## 1．功能與時序行為

| 要回答的問題 | 工具 | 怎麼看 |
| --- | --- | --- |
| 數值正確嗎 | Python / NumPy | Golden Model 以 INT32 算完整影像，輸出 expected.csv |
| 順序、筆數與每拍行為正確嗎 | Icarus Verilog、vvp | testbench 按 out_valid 逐筆檢查。每張應有 900 筆，第一個錯誤印出 row、col、expected、actual、cycle |
| 哪一拍開始出錯 | GTKWave，選用 | 以 `--wave` 產生 VCD，看 clk、rst、in_valid、in_ready、out_valid、out_data |
| 面積與使用的 cell | Yosys、ABC | RTL 資源看 rtl.rpt，SKY130 映射後看 area.rpt |
| 關鍵路徑與可行週期 | OpenSTA | 在 timing.rpt 看 setup、hold、Startpoint、Endpoint、slack 和時序約束覆蓋情況 |

六組[標準測資](../tb/vectors/README.md)涵蓋亂數、方向、零、兩端極值與空拍。每組比對 900 個 INT32，拒絕 X/Z、過早輸出與逾時。收完後再觀察 16 拍，檢查多餘輸出。所有已登記核心都逐拍檢查 ready、valid 是否符合其 latency 和 II。

## 2．如何讀 cycle 統計

每個 case 從 reset 結束後第一個可送入的上升緣算 cycle 0。最後輸出在 cycle L 取走時，已經過 L 個完整時脈週期。reset 和收尾的 16 拍不列入。

| CSV 欄位 | 意義 |
| --- | --- |
| outputs | 收到並核對正確的有效輸出數 |
| latency | 第一筆輸出取樣邊緣減去第一筆輸入接收邊緣，單位 cycles |
| frame_cycles | 從 cycle 0 到最後有效輸出之間的週期數，含等待接收、啟動與排空 |
| output_span | 最後輸出邊緣 − 第一筆輸出邊緣 + 1，包含中間的空拍 |
| idle | 還有 window 要送，但來源未送出有效資料的拍數 |
| blocked | in_valid=1 且 in_ready=0 的拍數，代表 core 暫時無法接收 |
| outputs_per_cycle | outputs ÷ frame_cycles，包含整張圖的等待成本 |

P9 連續供料下，第 0 拍送入第一筆，第 1 拍收到第一筆，第 900 拍取走最後一筆，得到 900 ÷ 900 = **1 output/cycle**。gaps 版額外插入 224 個空拍，900 ÷ 1124 ≈ **0.800712 output/cycle**。這個案例只驗證停送資料時的行為。

穩態速率用 `(outputs − lanes) / (output_span − 1)`，前提是有多筆分開取樣的交易。比較 memory 時，系統計時起點改成第一筆外部讀取可發生的時刻，包括準備第一個 window、換列與最後排空。

## 3．三種 throughput

以下全部換算成「每拍可完成幾個輸出像素」，方便找瓶頸。假設權重已載入、輸出可隨時接收。

| 名稱 | 計算或取得方式 |
| --- | --- |
| Compute throughput | Ideal 持續供料下量測。若每拍有 M 個乘法且每點要 9 次，乘法資源給出的理想上限為 M/9，還需考慮輸出路數與控制開銷 |
| Memory throughput | 理想穩態上限為輸入頻寬 B（bits/cycle）除以每輸出的新讀取量 R（bits/output）。另記實際讀取總量 |
| Effective throughput | 整張圖有效輸出數 ÷ 系統實測總週期。穩態理想上限取 compute 和 memory 兩者較小值 |
| 每秒輸出量 | outputs/cycle × 實際採用的 clock frequency。MHz 乘上 outputs/cycle 可直接得到 Moutputs/s |
| 面積效率 | 每秒輸出量 ÷ 同範圍的 standard cell area。core 與含 buffer 系統分開列 |

例如 P9 在 24 bits/cycle、重讀 9 個像素時，供料上限為 24/72 = 1/3 output/cycle。換成水平重用後，同一列可達 24/24 = 1。考慮換列與啟動後，整張的[實際速率](ablation.md)為 0.9365。若硬體提高 Fmax，固定 bits/cycle 將同步提高所需 bits/s。

## 4．合成面積

執行 `python scripts/run.py all`，先通過功能測試，再讀入指定核心和[固定的 Liberty](../config/sky130/README.md)。

1. 在 [rtl.rpt](../results/rtl.rpt) 找 `$mul_16` 與 `$add_32`，這是合成前的運算資源。P9 有 9 個乘法與 8 個加法。
2. Yosys 執行 synth、dfflibmap、ABC，檢查連線及殘留的通用元件，再以 stat -liberty 統計面積。mapped.v 交給 OpenSTA。
3. 在 [area.rpt](../results/area.rpt) 找 cells 和 Chip area。P9 映射為 **3463 個 cells、29192.9984 µm²**。21 個 DFF 已包含在內。高位有相同的符號延伸，工具能共用等值位元，32-bit 介面仍然保留。

這裡量到的是合成後標準元件面積總和，範圍只有 core。實際晶片面積還會受佈局、繞線、記憶體與其他模組影響。Testbench、NumPy 及外部資料儲存不計入。

## 5．時序、slack 與 Fmax

[共用 SDC](../config/timing.sdc) 採用以下實驗假設。20 ns 是共同檢查點，等於 50 MHz。更換任何預算後，所有對照組要一起重跑。

| 條件 | 數值 |
| --- | --- |
| Library | SKY130 HD TT，1.8 V，25°C |
| Clock period、clock transition | 20.0 ns、0.10 ns |
| Input delay（min / max）、input transition | 0.10 / 0.50 ns、0.10 ns，包含同步 reset |
| Output delay（min / max）、負載 | −0.05 / 0.50 ns、0.005 pF = 5 fF |

打開 [timing.rpt](../results/timing.rpt)，先確認時脈和單位，再讀 Worst setup path。這次最緊的路徑從 window[4] 到 _6902_/D，對應 out_data[18] 的輸出暫存器。內部沒有 pipeline register，因此最長路徑可以從輸入埠出發。合成後的 instance 名稱可能隨版本改變。

```text
setup slack        = required time - arrival time
                   = 19.89231 - 7.29628 = +12.59603 ns
estimated Tmin     = 20.00000 - 12.59603 = 7.40397 ns
estimated Fmax     = 1000 / 7.40397 ≈ 135.063 MHz
minimum hold slack = +0.18309 ns
```

正 slack 表示在這些條件下有餘裕，負值表示該檢查違反。Hold 要另外檢查，放慢時鐘通常無法修正 hold 違反。Fmax 公式假設單時脈、單週期 setup 路徑和固定的 I/O 預算。若有漏約束、hold 失敗或多時脈，應先檢查報告。

P9 在 50 MHz、持續完整供料下為 **50 Moutputs/s**。用上述估算 Fmax 外推則約 **135.063 Moutputs/s**。這是單一 TT corner、理想時脈、尚未取得佈線寄生參數時的 **post-synthesis estimate**。VCD 的模擬時脈只負責驅動功能測試。

## 6．整套實驗的量測與重現

`python scripts/ablation.py --jobs 4` 會從頭重跑。這次完整流程在 Windows 上使用 OSS CAD Suite 的 Icarus 14.0 devel、Yosys 0.72+25、OpenSTA 3.2.0、Python 3.10.5、NumPy 1.24.2、Matplotlib 3.7.1。在同一份工作目錄同時重跑不同批次可能覆寫同一個 build 目錄。重跑時先等上一批結束。

若電腦同時裝有多份 Icarus，可在專案根目錄開一個新的 PowerShell，依下例暫時優先使用 OSS CAD Suite。第一行依安裝位置調整，關閉該視窗後設定即失效。若在 `config/tools.local.json` 內指定了執行檔，腳本會優先使用該檔案中的設定。

```powershell
$env:YOSYSHQ_ROOT = 'D:\DSP_VISL\tools\oss-cad-suite'
$env:Path = @("$env:YOSYSHQ_ROOT\bin", "$env:YOSYSHQ_ROOT\lib", $env:Path) -join ';'
Get-Command iverilog, vvp | Select-Object Name, Source
python scripts/ablation.py --jobs 4
```

| 輸出 | 列數 | 內容 |
| --- | ---: | --- |
| [core_checks.csv](../results/ablation/core_checks.csv) | 36 | 6 核心 × 6 測資，理想供料 |
| [system_checks.csv](../results/ablation/system_checks.csv) | 324 | 6 核心 × 3 供料方式 × 3 頻寬 × 6 測資 |
| [gate_checks.csv](../results/ablation/gate_checks.csv) | 18 | 每份系統網表再跑 24 bits/cycle 的 gaps，檢查功能及週期 |
| [timing.csv](../results/ablation/timing.csv) | 30 | 6 個核心、6 個供料器、18 個系統各自的面積、最大與最小路徑及電氣檢查 |
| [cores.csv](../results/ablation/cores.csv) / [systems.csv](../results/ablation/systems.csv) | 6 / 54 | 持續供料 random case 的主比較表 |

### 週期與流量

每一個 bits_per_cycle 上限代表當拍能提供的最大資料量，外部無額外讀取延遲。未用的頻寬不累積。來源在 [tb_system.sv](../tb/tb_system.sv) 中依需求排列像素。只有 valid 與 ready 同時成立才增加 reads 和 read_cycles。若被擋住，來源保留尚未接收的資料。未使用的 bus 位元刻意設成 X，以找出讀過界的實作。

- compute_px_cycle = lanes ÷ II。測試會核對實際交易間距與乘法器數。
- memory_px_cycle = 900 ÷ read_cycles。這是連續完成有效讀取時，計入讀取粒度和換列成本的供料能力。它排除核心反壓和空拍，包含 M2 每拍只吃一點的限制。
- effective_px_cycle = 900 ÷ frame_cycles。utilization_pct 是此值除以 compute_px_cycle 的百分比。
- starved 是核心可接收但還沒有 window 的週期，含首窗填充。blocked 是有可送的 window 但核心忙碌的週期。兩者不可直接相加作為額外延遲，因為 blocked 期間核心正在運算。
- 每張都檢查 `frame_cycles = (900 / lanes − 1) × II + latency + starved`，同時逐點核對 window、RTL 結果和讀取量。first_window、first_output 從 cycle 0 計算。
- target_mpx_s 使用共同 50 MHz。estimated_mpx_s 乘該設計估算 Fmax。input_bits_s_at_fmax 是以設定上限乘時脈的頻寬預算，實際平均資料需求可由 reads × 8 × Fmax ÷ frame_cycles 計算。estimated_mpx_s_mm2 以估算速率除以標準元件面積（mm²）。

### 合成與時序的比較邊界

先映射可重用的 core 和供料器，依 [共用 RTL 接線](../rtl/conv_system.v) 將兩份網表接起來，再以 [compose.ys.in](../scripts/compose.ys.in) 展平並重新做結構檢查、面積統計及整體 STA。此方法讓同一個已映射核心可搭配不同供料器，不做跨模組的重新邏輯最佳化。輸入上限是執行時設定，三個頻寬共用該系統的電路與保守時序，沒有固定模式做常數最佳化。各份 [原始報告](../results/ablation/reports/) 都保留最差 setup 和 hold 路徑。

每次 STA 還會檢查 max_slew 和 max_capacitance。初版控制訊號有高扇出，特別是同時驅動兩列歷史暫存器的 enable。對有電氣違規的網表，[fanout.py](../scripts/fanout.py) 將 cell 驅動的內部訊號依每組最多 8 個接收腳建立非反相 sky130_fd_sc_hd__buf_4 緩衝樹，再重新統計面積及跑 STA。buffers_added 為該步新增數，系統的 total_added_buffers 包含先前模組內已加入的 buffer。原始 STA 留在該次 build 目錄的 before_buffers.rpt。

最後 [gate_check.py](../scripts/gate_check.py) 從同一份 Liberty 產生功能模型，搭配映射後系統和原有 scoreboard 檢查取樣結果。這是零延遲功能模擬。時序結論來自 STA，沒有 SDF 回標、實體繞線、真實 SRAM、額外記憶體仲裁或多 corner signoff。

## 7．文獻指標與功耗

[文獻評估指標](metrics.md)在上述 CSV 之上加算 roofline、乘法器使用率、讀取量 ÷ 下限、晶片上儲存、AT 與 AT²、GOPS/mm²，以及影像寬度的推算模型。功耗由 [paper_metrics.py](../scripts/paper_metrics.py) 對每份映射後網表做 gate-level 模擬，用 VCD 標注 activity 後以 OpenSTA `report_power` 計算。這仍是零延遲 activity，不含 glitch、clock tree 和繞線寄生。

| 輸出 | 列數 | 內容 |
| --- | ---: | --- |
| [cores.csv](../results/metrics/cores.csv) | 6 | 核心的 GOPS、使用率、暫存器開銷、AT、AT²、功耗與能耗 |
| [systems.csv](../results/metrics/systems.csv) | 54 | 系統的 roofline、讀取量比值、供料器暫存、功耗與能耗 |
| [power.csv](../results/metrics/power.csv) | 66 | 每次 gate-level 執行的 internal、switching、leakage，分 sequential 與 combinational |
| [scaling.csv](../results/metrics/scaling.csv) | 54 | K = 3、5、7，W = 32 至 1024 的讀取量與視窗暫存 |
