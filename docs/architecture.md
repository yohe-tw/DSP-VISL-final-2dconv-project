# 專案架構與接手方式

## 從一次模擬看懂資料流

```text
               ┌── NumPy Golden Model ────── expected.hex ──────────┐
image + kernel ┤                                                     ▼
               └── image.hex + kernel.hex → testbench → RTL core → 逐點比對
                                              │             │        │
                                         準備 window    out_valid   actual.csv
                                              └── 計數 ──────────→ summary CSV

RTL core + SKY130 Liberty → Yosys / ABC → area.rpt + mapped.v
                                            mapped.v + Liberty + SDC → OpenSTA → timing.rpt
```

Golden Model 用矩陣運算得到答案。Testbench 另外從原始影像抓取 window，沒有直接從 Python 接收打包好的 window，能檢查 row-major 位址和 lane 排列。核心每收到一個 window 就算一個輸出，逐點重建 30×30 影像的工作由測試流程完成。

## 哪裡放什麼

```text
.
├── README.md                         組員入口、重跑方式與結果
├── requirements.txt                  NumPy、Pillow 與 Matplotlib 需求
├── config/
│   ├── timing.sdc                    時序限制，全部核心共用
│   ├── sky130/                       TT Liberty、來源、SHA-256、授權
│   └── tools.local.json              個人可選的執行檔路徑，不進 Git
├── examples/                         32×32 灰階照片與不對稱 kernel CSV
├── model/
│   ├── golden.py                     算答案、建測資、讀寫矩陣
│   ├── grayscale.py                  灰階與 INT8 的轉換、另存 RTL 結果
│   └── inspect.html.in               單張圖的離線逐點檢視範本
├── rtl/
│   ├── core/                         P1、P3、P9、S2、S4、U2 頂層
│   ├── common/                       folding 與 pipeline 參數化模組
│   ├── memory/conv_front.v           M0 重讀、M1 滑窗、M2 兩列緩衝
│   └── conv_system.v                 連接前端與核心
├── tb/
│   ├── tb_conv3x3.sv                 送 window、檢查結果、量 cycle
│   ├── tb_system.sv                  限速來源、比對每個 window 與輸出
│   └── vectors/README.md             測資定義與格式
├── scripts/
│   ├── run.py                        模擬、合成、STA 與彙整入口
│   ├── run_sim.ps1                   PowerShell 模擬捷徑
│   ├── synth.ys.in                   Yosys 腳本範本
│   ├── ablation.py                   排程完整實驗
│   ├── systems.py / compose.ys.in     供料模擬與網表組合
│   ├── fanout.py                     負載超限時插入 SKY130 buffer
│   ├── gate_check.py                 系統網表功能驗證
│   ├── summarize.py / plot_results.py 匯出實驗報表與圖
│   └── timing.tcl                    OpenSTA 指令
├── results/                          P9 快照與 ablation/ 完整報告
├── docs/
│   ├── specification.md              功能、bit width、握手協定
│   ├── architecture.md               本文件
│   ├── walkthrough.md                用一個實際像素講解程式與波形
│   ├── ablation.md                   研究變因、量測結果與架構取捨
│   ├── evaluation.md                 評估指標、算式與報告讀法
│   └── references/                   專題討論與工具教學兩份原文
└── build/<core>/                     執行時產生，Git 忽略
```

### 每次執行會寫入哪些檔案

- `build/<core>/<case>/` 包含 image、kernel、expected、actual 的 CSV 與 HEX、sim.log，以及選用的 wave.vcd。
- 灰階照片的 case 另提供 grayscale.csv、output.png 和 inspect.html，詳見[逐點導讀](walkthrough.md)。
- `build/<core>/sim_summary.csv` 對應最近一次 sim 的測試集合。帶入單一 case 時只列該 case。
- `build/<core>/all_summary.csv` 對應最近一次完整流程，包含面積及時序結果。另有 synth.ys、synth.log、rtl.rpt、area.rpt、mapped.v 和 timing.rpt。
- `build/sys_<variant>_m<mode>/<bits>/<case>/` 保存系統模擬結果。整合後的 mapped.v、area.rpt、timing.rpt 位於各系統目錄。完整實驗另寫入 [results/ablation](../results/ablation/)。

## 怎麼接入另一種架構

可參考 [P3 頂層](../rtl/core/conv3x3_fold3.v)，檔名與 module 同名。保留 [P9](../rtl/core/conv3x3_parallel.v) 作為對照，遵循[介面規格](specification.md)。折疊版本分批處理時會保存未使用的像素並控制 in_ready。

用以下指令測試 P3。

```powershell
python scripts/run.py sim --core conv3x3_fold3 --case gaps --wave
python scripts/run.py all --core conv3x3_fold3
```

run.py 會傳入 Icarus 的 CORE 巨集，並展開合成範本。模擬與合成共用 core_sources() 的檔案清單。SCHEDULE 登記每次輸出點數、latency 和 II，testbench 逐拍檢查。加入新版本時也更新 summarize.py 的標籤與圖表設定。

## Memory 組的接點

`tb/tb_conv3x3.sv` 直接計算地址並填滿 window。系統測試由 `tb/tb_system.sv` 依上限供應原始像素，經 [conv_front](../rtl/memory/README.md) 組窗後才接核心。每筆核對所有輸入位址對應的像素，並獨立比對最後輸出。實測詳見[實驗結果](ablation.md)。

## 舊討論怎麼用

[專案討論原文](references/project-discussion.md) 和[工具入門原文](references/tool-guide.md)完整保留了討論當時的選項、概念性數字、評估與指令。原文的 64×64、範例路徑、平台安裝方式等屬於背景資料。實際執行以 [README](../README.md) 與固定規格為準。
