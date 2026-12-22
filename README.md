# 2D Convolution Hardware Architectures

在同一張 32×32 影像上，比較運算平行度、pipeline 深度和輸入頻寬如何影響面積與吞吐量。核心問題是 **當供料受限時，多放乘法器能增加多少每秒輸出量？**

已完成六種核心、三種供料電路、三個輸入頻寬，以及共用的 NumPy、Icarus、Yosys 與 OpenSTA 評估流程。可從[實驗結果](docs/ablation.md)開始，或直接查看[六個核心](results/ablation/cores.csv)與[54 組系統](results/ablation/systems.csv)。

固定 50 MHz、24 bits/cycle 時，逐窗重讀下 P3 和 P9 都約 16.7 Moutputs/s。加入水平重用後，P9 提升到 46.8 Moutputs/s。每張圖都包含從第一筆可讀到最後一點送出的完整週期。

![每個架構在不同輸入頻寬的有效吞吐量](results/ablation/bandwidth.png)

## 先跑一次

從有這份 README 和 `.git` 的目錄開啟 PowerShell。模擬需要 Python 3.10、NumPy、Pillow 和 Icarus Verilog（iverilog、vvp）。完整報告另使用 Matplotlib。

```powershell
python -m pip install -r requirements.txt
python scripts/run.py sim
```

預期看到 random、asymmetric、zero、max、min、gaps 六行 `PASS 900/900`。任一處不符都會以非零狀態結束。只想展示一組以及看波形時可用以下指令，最後一行需要 GTKWave。

```powershell
.\scripts\run_sim.ps1 --case asymmetric --wave
Get-Content build/conv3x3_parallel/asymmetric/actual.csv -TotalCount 2
gtkwave build/conv3x3_parallel/asymmetric/wave.vcd
```

這組 kernel 只保留右上角像素。開啟同資料夾的 image.csv，第一列第 3 個值應等於 actual.csv 的第一個值。expected.csv 由 Python 計算，actual.csv 來自 Verilog。

### 從灰階照片跑到 RTL 輸出

用 [32×32 範例照片](examples/camera32.png) 展示邊緣偵測。第二行用預設瀏覽器開啟離線檢視頁，點選輸出圖即可檢查對應的九個輸入、權重和乘積。[逐點程式導讀](docs/walkthrough.md)用同一張圖串起 Python、Verilog、testbench 和波形。

```powershell
python scripts/run.py sim --image examples/camera32.png --filter edge --wave --output build/demo.png
Start-Process .\build\conv3x3_parallel\photo_edge\inspect.html
```

用自己的圖片時換掉 `--image` 路徑即可。支援 32×32 的 8-bit 灰階 PNG、BMP、JPEG 等，彩色圖會轉灰階，其他尺寸會回報錯誤。每次產生 30×30 的 output.png。可選的 `--output` 另存一份 PNG，路徑請與輸入分開。

| 選項 | 計算方式與顯示規則 |
| --- | --- |
| `--filter edge`（預設） | 中心 4、上下左右 −1，顯示絕對值 |
| `--filter sharpen` | 中心 5、上下左右 −1，保留亮度並加強邊緣 |
| `--filter blur` | 以 1、2、1 的外積加權，顯示時除以 16、四捨五入 |
| `--filter identity` | 只取中心像素，結果應等於原圖裁掉一圈 |
| `--kernel examples/top_right.csv` | 自訂 3×3 signed INT8 矩陣，直接顯示原始灰階運算值 |

預設採專案定義的 cross-correlation。加上 `--convolution` 會先把權重旋轉 180°。四個內建濾鏡都對稱，請用不對稱 kernel 觀察差異。

```powershell
python scripts/run.py sim --image examples/camera32.png --kernel examples/top_right.csv --output build/correlation.png
python scripts/run.py sim --image examples/camera32.png --kernel examples/top_right.csv --convolution --output build/convolution.png
```

結果位於 `build/<core>/photo_<濾鏡名稱>/`，自訂 kernel 使用 `photo_custom/`。相同名稱重跑會更新該目錄。actual.csv 為 signed RTL 輸出，grayscale.csv 已補回灰階偏移，output.png 為最後限制在 0 到 255 的顯示圖。評估硬體正確性使用 raw INT32 資料。

### 使用 signed INT8 的 CSV 測資

可傳入 32×32 和 3×3 的純數字 CSV，逗號分隔、無標題、每個元素都是 −128 至 127 的整數。以下指令沿用剛才產生的檔案，替換兩個路徑即可測自己的資料。

```powershell
python scripts/run.py sim --image build/conv3x3_parallel/asymmetric/image.csv --kernel build/conv3x3_parallel/asymmetric/kernel.csv
```

結果放在 `build/conv3x3_parallel/custom/actual.csv`。影像保留 signed INT32 數值，顯示成灰階時再另外縮放。

### 單一架構與完整評估

安裝可在終端機呼叫的 Yosys（含 ABC）與 OpenSTA（sta）。[SKY130 HD TT 元件庫](config/sky130/README.md) 已包含在 repo 中。PowerShell 可直接執行以下指令。

```powershell
yosys -V
sta -version
python scripts/run.py all
Get-Content build/conv3x3_parallel/all_summary.csv
```

如果工具不在 PATH，可在 `config/tools.local.json` 只列出需要指定的路徑。此檔由 Git 忽略，路徑請換成本機的實際位置。設定後直接執行 Python 指令，設定只對本專案腳本生效。

```json
{
  "yosys": "D:/eda/bin/yosys.cmd",
  "sta": "D:/eda/bin/sta.cmd"
}
```

模擬工具也支援 `iverilog`、`vvp` 兩個鍵。若使用作業系統的 PATH，工具需連同所需的執行環境一起設好。各平台都可直接使用 Python 入口。完整評估會先跑模擬，再進行映射、面積統計、時序分析和彙整。

| ID | `--core` 名稱 | 內容 |
| --- | --- | --- |
| P1 | conv3x3_fold1 | 共用單一乘法器，九拍一筆 |
| P3 | conv3x3_fold3 | 三顆乘法器，三拍一筆 |
| P9 | conv3x3_parallel | 原始基準，預設核心 |
| S2 | conv3x3_pipe2 | 兩級 pipeline |
| S4 | conv3x3_pipe4 | 四級 pipeline |
| U2 | conv3x3_unfold2 | 18 個乘法器，每筆交易兩個輸出 |

不加 `--memory` 時只測核心。加上 M0 逐窗重讀、M1 水平滑窗或 M2 兩列 line buffer，可指定 `--bits 8`、`24`（預設）或 `72`。以下指令依序示範核心、系統與雙路影像處理。

```powershell
python scripts/run.py sim --core conv3x3_pipe4 --case gaps
python scripts/run.py all --core conv3x3_fold3 --memory M0 --bits 24
python scripts/run.py sim --core conv3x3_unfold2 --memory M1 --bits 72 --image examples/camera32.png --wave
```

最後一條會在 `build/sys_unfold2_m1/72/photo_edge/` 產生 output.png、inspect.html、wave.vcd 以及測試資料。系統的 CSV 在 `build/sys_unfold2_m1/72/sim_summary.csv`。

### 重跑整個研究

```powershell
python scripts/ablation.py --sim-only
python scripts/ablation.py --jobs 4
```

可直接選第二條完成全流程。第一條只跑 360 組 RTL 模擬，結果在 `build/ablation/simulation.json`。第二條會再做 SKY130 映射、系統組合、STA、18 組閘級回歸，更新 [results/ablation](results/ablation/) 的 CSV、原始報告和兩張圖。可用 `--jobs 1` 降低同時執行的工作數。閘級模擬在本機以 OSS CAD Suite 內的 Icarus 14 跑得較快。

## Winograd 實驗

沿用相同的輸入視窗和供料方式，比較 U2 與整數 Winograd，也觀察 W6、W4 共用乘法器後的代價。固定 50 MHz 時，W12 在九組供料設定下都與 U2 同速，M1 系統面積減少 10.16%。推導與數據見 [Winograd 實驗](docs/winograd.md)。

```powershell
python scripts/winograd_study.py --sim-only
python scripts/winograd_study.py --jobs 4
```

## 固定規格

| 項目 | 組內基準 |
| --- | --- |
| 影像與輸出 | 32×32 單通道 → 30×30，共 900 點，row-major |
| Kernel | 可設定 3×3，整張固定。直接對位相乘再加總，採 cross-correlation，不翻轉 |
| 數值 | signed INT8 像素和權重、signed INT32 輸出，無 bias、activation 或截斷 |
| 空間設定 | stride 1、無 padding |
| 基準電路 | 9 個乘法器、8 個加法器組成 4 層 balanced adder tree，僅在輸出暫存 |
| 介面 | 上升緣採樣，同步高有效 reset。in_valid 與 in_ready 同時為 1 時接收，out_valid 為 1 時取走結果 |
| 合成與 STA | SKY130 HD TT，25°C、1.8 V，共用 20 ns 時脈與 [I/O 約束](config/timing.sdc) |

[固定規格與介面時序](docs/specification.md)列出打包方式、延遲定義和加法樹。正式比較時各組保持相同運算規格與 library。

## Ablation 項目

| 研究變因 | 版本 | 本輪要比較的內容 |
| --- | --- | --- |
| 平行度 / folding | P1、P3、P9 | 固定理想供料，比較 1、3、9 個乘法器的面積和 cycles/output |
| Pipeline | P9 的 1、2、4 stages | 固定運算資源，比較 latency、Fmax 和暫存器成本 |
| Memory | 重讀、sliding window、line buffer | 固定核心，改變每拍可讀位元數與資料重用方式 |
| 交互實驗 | P3 和 P9 各搭配重讀和滑窗 | 固定 24 bits/cycle，檢查何時增加乘法器仍有收益 |
| Unfolding | 同時計算相鄰兩點 | 量測第二路的面積與實際供料需求 |

各版的實作、實際讀取量、瓶頸與比較結論見 [Ablation 實驗結果](docs/ablation.md)。

## Evaluation 與本次實測

| 評估項目 | 取得方式 | P9 結果 |
| --- | --- | --- |
| 正確性 | NumPy + Icarus + vvp | 6 組各 900/900，合計 5400 點 |
| 延遲及有效速率 | [週期統計](results/summary.csv) | latency 1 cycle。連續供料 1 output/cycle，插入 224 拍空檔後為 0.800712 |
| 運算與面積 | Yosys [RTL 統計](results/rtl.rpt) 和 [area](results/area.rpt) | 9 個乘法、8 個加法。映射後 3463 cells，29192.9984 µm² |
| 時序 | OpenSTA [timing](results/timing.rpt) | 20 ns 下 setup slack +12.59603 ns，hold slack +0.18309 ns |
| 估算速度 | 由最小 setup slack 換算週期 | 合成後估算 Fmax 135.063 MHz，尚未佈線 |
| 記憶體與系統 | 限速來源、RTL buffer、window 和輸出逐點比對 | P9 搭配 M0 / M1 / M2 在 24 bits/cycle 下為 2701 / 961 / 1025 拍 |

本次環境為 Windows、Python 3.10.5、NumPy 1.24.2、Yosys 0.72+25（6655329b6）、OpenSTA 3.2.0。原始 P9 快照使用 Icarus Verilog 12.0 devel，完整實驗使用 OSS CAD Suite 內的 14.0 devel。不同工具版本可能改變映射和時序數字。詳細算式與比較範圍見 [Evaluation](docs/evaluation.md)。

### 文獻評估指標

在同一批結果上另外計算文獻常用的指標，並以 gate-level VCD 和 OpenSTA 估算功耗。方法、出處與限制見[文獻評估指標](docs/metrics.md)，數據在 [results/metrics](results/metrics/)。

| 指標 | 出處 | 主要結果 |
| --- | --- | --- |
| Roofline 與 arithmetic intensity | Williams 2009、Zhang FPGA'15 | 54 組系統全部達到 roofline 上限的 97.6% 以上 |
| 乘法器使用率、峰值與實測 GOPS | Sze 2020 | 24 bits/cycle 下 P9 + M0 為 33%，P9 + M1 為 94% |
| 讀取量 ÷ 下限、晶片上儲存 | Eyeriss JSSC'17、Chen 2020 | M0 / M1 / M2 為 7.91× / 2.81× / 1.00×，M2 多用約 464 個 DFF |
| 功耗、pJ/output、GOPS/W | Horowitz ISSCC'14、Sze 2020 | P9 核心 26.5 pJ/output。24 bits/cycle 下 P9 + M1 的 36 pJ 最低 |
| 相同吞吐量功耗、AT、AT²、暫存器開銷 | Parhi 1999、Thompson 1979 | S4 的 AT² 為 P9 的 0.52 倍，但 10 Moutputs/s 時多耗 47% 功率 |
| 可擴展性 | Sze 2020 | 影像寬 1024 時，M2 需約 16 kbit 列暫存 |

```powershell
python scripts/paper_metrics.py --jobs 16
```

需先執行 `python scripts/ablation.py` 產生 netlist，並在 PATH 中提供支援 `read_vcd` 的 OpenSTA。

## 專案結構與閱讀順序

| 位置 | 責任 |
| --- | --- |
| [model](model/golden.py) 和 [tb](tb/tb_conv3x3.sv) | Python 產生預期結果，testbench 從原圖抽取 window、比對輸出和計時 |
| [examples](examples/) 和 [灰階讀寫](model/grayscale.py) | 實際照片、不對稱權重、影像格式轉換與 RTL 結果顯示 |
| [rtl/core](rtl/core/) 和 [rtl/memory](rtl/memory/README.md) | 可替換的運算核心與供料模組 |
| [config](config/) 和 [scripts](scripts/run.py) | 共用元件庫、時序約束與執行流程 |
| [results](results/) 和本機 build/ | results 根目錄保留 P9 快照，ablation 子目錄放實驗報告，build 放可再生產物 |
| [docs](docs/architecture.md) | 資料流、檔案樹、架構與實驗設計 |

討論時可依序讀[規格](docs/specification.md)、[架構與接手方式](docs/architecture.md)、[實驗項目](docs/ablation.md)和[評估方法](docs/evaluation.md)。兩份早期討論各自保留原文，部分範例含其他尺寸、環境和假設數字。

- [專題進行方式與分工討論原文](docs/references/project-discussion.md)
- [硬體工具與流程入門原文](docs/references/tool-guide.md)
