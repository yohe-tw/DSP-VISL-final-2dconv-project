# 文獻評估指標

**以文獻常用的指標重新檢視同一批 ablation：54 組系統全部落在 roofline 上限的 97.6% 以上，瓶頸可由每拍可讀位元數和乘法器數直接預測。能耗方面，最省的是 P9 + M1，24 bits/cycle 下每點 36 pJ。逐窗重讀和兩列 line buffer 每點約多用 1.9 至 2.8 倍能量。**

這份文件沿用[實驗結果](ablation.md)的面積、時序和週期數，不重新定義任何既有欄位。新增的數字來自兩個地方：由既有 CSV 推導的比值，以及新做的 gate-level 功耗模擬。所有數字位於 [results/metrics](../results/metrics/)。

## 指標與出處

| 指標 | 出處 | 算法 | 欄位 |
| --- | --- | --- | --- |
| 乘法器使用率 | Sze et al., *How to Evaluate DNN Processors*, IEEE SSC Magazine 2020 | 實測 MAC/cycle ÷ 乘法器數 | `mult_utilization_pct` |
| 峰值與實測 GOPS | 同上；Eyeriss JSSC 2017，1 MAC = 2 ops | 峰值 = 2 × 乘法器 × Fmax。實測 = 18 ops × 估算每秒輸出量 | `peak_gops`、`sustained_gops` |
| Arithmetic intensity 與 roofline | Williams et al., *Roofline*, CACM 2009；Zhang et al., FPGA 2015 的 computation-to-communication ratio | intensity = 8100 MAC ÷ 讀取 byte 數。上限 = min(乘法器數, 每拍可讀 byte × intensity) | `mac_per_byte`、`roofline_mac_cycle`、`roofline_attained_pct`、`limited_by` |
| 讀取量和下限的比值 | Eyeriss JSSC 2017 的 DRAM access/MAC；Chen, Han, Wang, *Communication Lower Bound in Convolution Accelerators*, 2020 | 實際讀取 pixel 數 ÷ 1024，1024 是每個 pixel 只讀一次的下限 | `reads_vs_lower_bound` |
| 晶片上儲存 | Sze et al. 2020，把 on-chip memory 算進 hardware cost | 供料器 DFF 數 = 系統 DFF − 核心 DFF；另列供料器面積和 sequential 面積占比 | `front_storage_bits`、`front_area_pct`、`seq_area_pct` |
| 功耗與每點能耗 | Horowitz, *Computing's Energy Problem*, ISSCC 2014；Sze et al. 2020 | gate-level VCD 標注 activity，以 OpenSTA 計算 internal、switching、leakage。pJ/output = 平均功耗 × 整張時間 ÷ 900 | `power_mw_50mhz`、`pj_per_output`、`pj_per_mac`、`gops_per_w` |
| 相同吞吐量下的功耗 | Parhi, *VLSI Digital Signal Processing Systems*, 1999，第 3 章 pipelining 與平行化的低功耗分析 | 每拍 dynamic 能量 × 達到 10 Moutputs/s 所需頻率 + leakage | `iso_mhz`、`iso_power_mw` |
| AT 與 AT² | Thompson, *Area-Time Complexity for VLSI*, 1979 | A = 面積，T = 每點時間 = 1 ÷ 估算每秒輸出量 | `at_um2_ns`、`at2_um2_ns2`、`at_vs_p9` |
| 暫存器開銷 | Parhi 1999，pipelining 和 folding 會增加暫存器 | DFF 數、sequential 面積占比、以估算 Fmax 換算的 latency ns | `dff`、`seq_area_pct`、`latency_ns_at_fmax` |
| GOPS/mm² | Sze et al. 2020 | 實測 GOPS ÷ 面積。比較時須註明 SKY130、post-synthesis、core 或 system | `gops_per_mm2` |
| 可擴展性 | Sze et al. 2020 | 以公式推算 W×W 影像、K×K kernel 的讀取量和視窗暫存。W = 32、K = 3 時須與實測讀取量相同 | [scaling.csv](../results/metrics/scaling.csv) |

## 一、核心單獨比較

testbench 直接提供完整 window。功耗使用 random case，在 50 MHz 下跑完整張圖。照片欄改用[範例照片](../examples/camera32.png)加上 edge 濾鏡。

| ID | 峰值 GOPS | GOPS/mm² | DFF 面積占比 | Latency ns | AT 相對 P9 | AT² 相對 P9 | 功耗 mW | pJ/output | 照片 pJ/output | GOPS/W | 10 Mout/s 功耗 mW |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| P1 | 0.22 | 16.2 | 41.4% | 83.1 | 5.15 | 57.8 | 0.90 | 162.1 | 167.2 | 111 | 1.621 |
| P3 | 0.54 | 30.7 | 26.1% | 33.6 | 2.71 | 12.3 | 1.30 | 77.9 | 73.5 | 231 | 0.779 |
| P9 | 2.43 | 83.3 | 1.4% | 7.4 | 1.00 | 1.00 | 1.32 | 26.5 | 13.3 | 680 | 0.265 |
| S2 | 2.25 | 82.6 | 13.1% | 16.0 | 1.01 | 1.09 | 1.53 | 30.6 | 15.2 | 589 | 0.305 |
| S4 | 3.49 | 111.4 | 20.3% | 20.6 | 0.75 | 0.52 | 1.93 | 38.8 | 21.8 | 464 | 0.388 |
| U2 | 4.10 | 75.3 | 2.4% | 8.8 | 1.11 | 0.66 | 2.54 | 25.4 | 12.6 | 707 | 0.254 |

[核心完整數據](../results/metrics/cores.csv)

- **Folding 省面積，卻不省能量。** P1 面積是 P9 的 46%，每點能耗卻是 6.1 倍。P1 每拍都要重新驅動 197 個暫存器、多工器和累加器，sequential 功耗占 58%。AT 是 P9 的 5.1 倍，AT² 是 57.8 倍。
- **理想供料下，乘法器使用率全部接近 100%，峰值與實測 GOPS 相差不到 0.4%。** 差距只來自整張的啟動與排空。供料受限時兩者才會明顯分開，見第二節。
- **Pipeline 改善時間，但在這套模型下不省能量。** S4 的 AT² 是 P9 的 0.52，GOPS/mm² 最高。但在 10 Moutputs/s 下，S4 需要 0.388 mW，比 P9 的 0.265 mW 多 47%。Parhi 書中 pipelining 能省功耗，前提是降低供電電壓，本實驗只有 1.8 V 一個 corner，無法得到這部分收益。zero-delay 模擬也看不到 glitch，所以 P9 深組合邏輯的實際功耗會被低估，詳見最後一節。
- **能耗和資料有關。** 換成照片後，P9 的每點能耗降到 13.3 pJ，約為 random 的一半。相鄰像素相近、kernel 有零係數，翻轉次數因此較少。比較能耗時要固定同一組資料，這也是 Sze et al. 強調的評估條件。

## 二、Roofline：供料與乘法器誰是瓶頸

![三種頻寬下的 roofline，點為實測 MAC/cycle](../results/metrics/roofline.png)

每個點的 x 是 arithmetic intensity，M0 為 1、M1 為 2.81、M2 為 7.91 MAC/byte；y 是整張實測的 MAC/cycle。灰色斜線是名目頻寬給出的上限，水平線是乘法器數。M2 的供料器每拍只收一個 pixel，所以在 24 和 72 bits/cycle 下，上限是虛線的 7.91，不是名目頻寬。表中的上限取名目頻寬和供料器實際接收量（`reads / read_cycles`）中較小的一個。

| 範圍 | 結果 |
| --- | --- |
| 54 組實測 ÷ roofline 上限 | 97.58% 至 99.99%。最低的是 P3 + M2，差距來自開頭先填滿前兩列的等待時間 |
| 24 bits/cycle、9 個乘法器 | M0 上限 3、M1 上限 8.44、M2 上限 7.91 MAC/cycle，實測分別為 3.00、8.43、7.90 |
| 72 bits/cycle、U2 + M1 | 上限 16.88，實測 16.84。這是唯一讓 18 個乘法器使用率超過 90% 的組合 |

這張圖直接回答專題的核心問題：**增加乘法器只會把水平線往上移，若點已經貼在斜線上，就不會更快。** P9 + M0 在 24 bits/cycle 下只用了 33% 的乘法器，換成 M1 後提高到 94%。[54 組完整數據](../results/metrics/systems.csv)也列出名目上限 `nominal_roofline_mac_cycle`，方便看出供料器本身的限制。

## 三、讀取量、儲存與可擴展性

![左：實測讀取量與供料器暫存；右：影像變大時視窗暫存的需求](../results/metrics/traffic_storage.png)

| 方式 | 讀取量 ÷ 下限 | P9 供料器 DFF | 供料器占系統面積（P9） | W = 1024 時的讀取量 / 輸出 | W = 1024 時的視窗暫存 |
| --- | ---: | ---: | ---: | ---: | ---: |
| M0 逐窗重讀 | 7.91× | 78 | 14.2% | 9.00 | 72 bits |
| M1 水平滑窗 | 2.81× | 83 | 13.4% | 3.01 | 72 bits |
| M2 兩列暫存 | 1.00× | 547 | 37.0% | 1.00 | 16408 bits |

- M2 達到通訊量下限，但需要多約 464 個 DFF。暫存量隨影像寬度線性增加，W = 1024 時約 16 kbit，實作上需要改用 SRAM。M1 只需固定的 3×3 視窗，讀取量則停在約 K 倍下限。這就是 Chen et al. 討論的讀取量與晶片上儲存之間的取捨。
- 模型在 W = 32 時與實測讀取量完全相同，腳本會檢查這一點。M2 實測 547 bits 比模型的 536 bits 多出計數器等控制位元。
- K = 5、7 時，M0 每點要讀 25、49 次，M1 在 W = 1024 時約 5.0、7.0 次，M2 仍約 1 次。完整表格見 [scaling.csv](../results/metrics/scaling.csv)。

## 四、能耗：讀取少不一定省電

![每點能耗。左為理想供料核心，右為 24 bits/cycle 系統](../results/metrics/energy.png)

| 24 bits/cycle | P9 pJ/output | S4 pJ/output | U2 pJ/output | P9 sequential 功耗占比 |
| --- | ---: | ---: | ---: | ---: |
| M0 | 101.9 | 138.7 | 194.7 | 22.0% |
| M1 | 36.1 | 49.4 | 65.8 | 22.5% |
| M2 | 67.9 | 82.2 | 96.6 | 59.2% |

- **M0 的能量多數花在等待。** P9 + M0 的功耗和 M1 相近，都約 1.7 mW，但整張時間是 M1 的 2.8 倍。暫存器沒有 clock gating，等待時一樣耗電，所以每點能耗是 M1 的 2.8 倍。若要讓供料受限的設計省電，需要 clock gating 或降頻。
- **M2 讀取最少，能耗卻比 M1 高 88%。** 512-bit 的列暫存每接收一個 pixel 就整段移位，sequential 功耗占 59%。Eyeriss 用相同的論點說明，晶片上的資料搬移也要計入能耗，而不只是外部讀取次數。這裡沒有計入外部記憶體的能量；若外部讀取的單價很高，M2 的總能耗可能反過來較低。依 Horowitz 2014 在 45 nm 的估計，DRAM 存取比 8-bit 乘法貴兩到三個數量級。
- **U2 只有在頻寬足夠時才划算。** 72 bits/cycle 下 U2 + M1 為 33.2 pJ/output，與 P9 + M1 的 34.0 相近，速度則快 1.9 倍。在 24 bits/cycle 下，U2 多出的 9 個乘法器閒置，能耗反而是 P9 的 1.8 倍。

## 五、方法與限制

**功耗流程。** 先用組員的 `scripts/ablation.py` 產生各設計的 SKY130 netlist 和 cell model，再對每個 netlist 跑 Icarus gate-level 模擬，逐點比對 900 筆輸出並輸出 VCD。接著用 OpenSTA `read_vcd` 標注 activity，以 `report_power` 計算功耗。統計區間從 reset 放開到最後一筆輸出，每個報告都確認 annotated pin 數大於 0、unannotated 為 0。原始報告在 [results/metrics/reports](../results/metrics/reports/)，彙整在 [power.csv](../results/metrics/power.csv)。

**限制。**

- Cell model 由 Liberty 產生，模擬是 zero-delay。功耗只計入有效翻轉，不含 glitch。深組合路徑的 P9、U2 會被低估，pipeline 版本的相對優勢因此被縮小。
- 沒有 clock tree，也沒有佈局繞線的寄生電容。clock 的功耗只計入 flip-flop 自身的 clock pin。
- 只有 TT、1.8 V、25°C 一個 corner，SKY130 的 leakage 在這個 corner 只有 nW 等級，所以無法分析降電壓。
- 相同吞吐量的功耗以 50 MHz 的每拍 dynamic 能量線性換算到所需頻率。只有在所需頻率不超過估算 Fmax 時才填值：P3 + M0 @ 8 bits 需要 90 MHz，超過 89.3 MHz，所以留空。
- 外部記憶體、輸出端和 testbench 都不計入，與組員的「core」「system」範圍一致。

**重現。** 這次在 Linux 上以 conda-forge 的 Yosys 0.72、Icarus Verilog 12.0 和自行編譯的 OpenSTA 3.2.0（cff14805）執行。先重跑一次組員的完整流程，`results/ablation` 的所有 CSV 和報告與原始提交完全相同，只有 OpenSTA 標頭的版本字串不同，之後還原組員的原檔。

```powershell
python scripts/ablation.py --jobs 8
python scripts/paper_metrics.py --jobs 16
python scripts/paper_metrics.py --reuse-power
```

第一行產生 netlist，同時會覆寫 `results/ablation`。第二行跑 66 組 gate-level 功耗（6 個核心各 2 組資料，加上 18 個系統各 3 種頻寬），在 56 核心的機器上約 7 分鐘。第三行只重新計算表格和圖，不重跑模擬。
