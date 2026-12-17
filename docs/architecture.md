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
├── requirements.txt                  NumPy 需求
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
│   ├── core/conv3x3_parallel.v       P9 乘法、加法樹、輸出暫存器
│   └── memory/                       後續資料重用與 buffer
├── tb/
│   ├── tb_conv3x3.sv                 送 window、檢查結果、量 cycle
│   └── vectors/README.md             測資定義與格式
├── scripts/
│   ├── run.py                        模擬、合成、STA 與彙整入口
│   ├── run_sim.ps1                   PowerShell 模擬捷徑
│   ├── synth.ys.in                   Yosys 腳本範本
│   └── timing.tcl                    OpenSTA 指令
├── results/                          保留供討論的 baseline 快照
├── docs/
│   ├── specification.md              功能、bit width、握手協定
│   ├── architecture.md               本文件
│   ├── walkthrough.md                用一個實際像素講解程式與波形
│   ├── ablation.md                   研究變因、實驗順序與分工
│   ├── evaluation.md                 評估指標、算式與報告讀法
│   └── references/                   專題討論與工具教學兩份原文
└── build/<core>/                     執行時產生，Git 忽略
```

### 每次執行會寫入哪些檔案

- `build/<core>/<case>/` 包含 image、kernel、expected、actual 的 CSV 與 HEX、sim.log，以及選用的 wave.vcd。
- 灰階照片的 case 另提供 grayscale.csv、output.png 和 inspect.html，詳見[逐點導讀](walkthrough.md)。
- `build/<core>/sim_summary.csv` 對應最近一次 sim 的測試集合。帶入單一 case 時只列該 case。
- `build/<core>/all_summary.csv` 對應最近一次完整流程，包含面積及時序結果。另有 synth.ys、synth.log、rtl.rpt、area.rpt、mapped.v 和 timing.rpt。
- [results/](../results/) 是保留的比較基準。一般執行只更新 build。提交新結果前確認本次指令成功，並記下工具版本、測資、元件庫及量測範圍。

## 新增一種單輸出架構

以 3 個乘法器的 folding 為例，建立 `rtl/core/conv3x3_fold3.v`，頂層 module 同名。保留 [P9](../rtl/core/conv3x3_parallel.v) 作為對照，遵循[介面規格](specification.md)。當核心還在分批處理，先用暫存器保存未使用的像素並控制 in_ready。

完成該檔後即可執行下列指令。

```powershell
python scripts/run.py sim --core conv3x3_fold3 --case gaps --wave
python scripts/run.py all --core conv3x3_fold3
```

run.py 會傳入 Icarus 的 CORE 巨集，並替換合成範本中的 @CORE@ 和 @LIB@。目前各版頂層採用單一 Verilog 檔。若拆成多個來源檔，需一起更新模擬與合成的來源清單。雙輸出 unfolding 需另外擴充 testbench 的交易格式。

## Memory 組的接點

目前 `tb/tb_conv3x3.sv` 直接計算地址並填滿 window。限速模型可先放在 testbench，另行計算讀取量。若實作實體 buffer，把它放在 `rtl/memory/`，再用 system top 接到不變的 core 介面。報告應分開列出 core 與 system 的面積、時序和起始週期，詳見[實驗規劃](ablation.md)。

## 舊討論怎麼用

[專案討論原文](references/project-discussion.md) 和[工具入門原文](references/tool-guide.md)完整保留了討論當時的選項、概念性數字、評估與指令。原文的 64×64、範例路徑、平台安裝方式等屬於背景資料。實際執行以 [README](../README.md) 與固定規格為準。
