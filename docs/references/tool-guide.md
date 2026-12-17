以你目前的背景（有寫過 ALU、接觸過 CPU Pipeline、Forwarding、Hazard，但已經三年沒有碰 Verilog），我認為你不需要重新學習完整的 Digital IC Design Flow，而是需要針對這次 Project 建立一套最小可用的硬體開發與分析流程。

先回答你的問題：

**Icarus Verilog 和 iverilog 其實是同一套工具，足夠完成 RTL Coding 與 Functional Simulation，但不足以完成這次專題的全部 Architecture Analysis。**

你真正需要新增學習的工具主要只有 **Yosys（Logic Synthesis）與 OpenSTA（Static Timing Analysis）**。其他工具大多是輔助開發使用。

# **一、這次 Project 需要哪些工具？**

| 工具                          | 用途                           | 必要性         | 學習負擔 |
| --------------------------- | ---------------------------- | ----------- | ---- |
| VS Code                     | 撰寫 Verilog                   | 必要（可換其他編輯器） | 幾乎沒有 |
| Icarus Verilog (`iverilog`) | RTL 編譯                       | 必要          | 複習即可 |
| `vvp`                       | 執行 RTL Simulation            | 必要          | 複習即可 |
| GTKWave                     | 查看 Waveform                  | 強烈建議        | 低    |
| Python / NumPy              | Golden Model、測資、實驗分析         | 必要          | 你已經會 |
| **Yosys**                   | Logic Synthesis、硬體資源分析       | 必要          | 中低   |
| **OpenSTA**                 | Critical Path、Timing、Fmax 分析 | 強烈建議        | 中    |
| Standard Cell Library       | 提供邏輯閘的面積及延遲資料                | 實體面積與時序分析需要 | 低至中  |
| Makefile                    | 自動化編譯與實驗                     | 建議          | 低    |
| Git                         | 組員協作、版本管理                    | 建議          | 你已經會 |
| Verilator                   | 更快速的 Simulation、Lint         | Optional    | 低至中  |
| Vivado / Quartus            | FPGA Synthesis、部署            | 不需要         | 中高   |
| Cadence Innovus             | Place & Route                | 不需要         | 高    |

你們的 Project 不需要做真正的晶片，也不需要購買 FPGA。以目前承諾的實作範圍來說，完全可以採用免費的 Open-source EDA Toolchain。

# **二、先理解整個開發流程**

這張圖很重要，因為它能說明為什麼只有 Icarus 不夠。

**Python Golden Model**

NumPy Convolution生成測資與正確答案

**Verilog RTL**

Folded / Parallel / Pipeline設計硬體架構

**Testbench + Icarus Verilog**

RTL Simulation驗證每個架構算出來的結果是否正確

**GTKWave**

觀察 clock、valid、register、stall確認 Latency 與 Cycles per Output

以下是你以前可能沒接觸過的流程

**Yosys — Logic Synthesis**

將 RTL 轉換為邏輯閘及 Flip-flop

**Area Report**

Cell CountStandard Cell Area

**Gate-level Netlist**

實際邏輯閘連接關係輸入 OpenSTA

**OpenSTA — Static Timing Analysis**

Critical Path、Timing Slack、Fmax

**Python / Matplotlib**

Area–Throughput Trade-off整理實驗數據與 Final Presentation

你以前做 ALU 或 CPU 的作業，很可能只做到前半段：寫 Verilog、跑 Testbench、看 Waveform。

但這次老師希望你們比較不同 Architecture 的優劣，因此後半段的 Synthesis 與 Timing Analysis 才是你需要補上的新知識。

# **三、重新複習 Icarus Verilog**

## **3.1 Icarus、iverilog、vvp 的關係**

這三個名稱容易搞混，其實是同一套工具的不同部分。

| 名稱             | 意義                       |
| -------------- | ------------------------ |
| Icarus Verilog | 整套 Verilog Simulation 軟體 |
| `iverilog`     | Compiler                 |
| `vvp`          | Simulation Runtime       |
| GTKWave        | 獨立的 Waveform Viewer      |
| `.v`           | Verilog Source Code      |
| `.vvp`         | 編譯後的 simulation 程式       |
| `.vcd`         | 記錄 signal 隨時間變化的檔案       |

官方文件：[Icarus Verilog Documentation](https://steveicarus.github.io/iverilog/?utm_source=chatgpt.com)。

## **3.2 用一個簡單的電路恢復手感**

先不要急著寫 Convolution。我建議你先重新寫一個帶有 Register 的乘法器，確認自己還記得整個開發流程。

**multiplier.v**

```
module multiplier (
    input wire clk,
    input wire rst,
    input wire signed [7:0] a,
    input wire signed [7:0] b,
    output reg signed [15:0] y
);

    always @(posedge clk) begin
        if (rst)
            y <= 0;
        else
            y <= a * b;
    end

endmodule
```

**tb_multiplier.v**

```
`timescale 1ns/1ps

module tb_multiplier;

    reg clk = 0;
    reg rst = 1;
    reg signed [7:0] a = 0;
    reg signed [7:0] b = 0;
    wire signed [15:0] y;

    multiplier dut (
        .clk(clk),
        .rst(rst),
        .a(a),
        .b(b),
        .y(y)
    );

    always #5 clk = ~clk;

    initial begin
        $dumpfile("wave.vcd");
        $dumpvars(0, tb_multiplier);

        @(negedge clk);
        rst = 0;
        a = 3;
        b = 5;

        @(negedge clk);
        if (y !== 16'sd15)
            $fatal(1, "Test 1 failed");

        a = -4;
        b = 7;

        @(negedge clk);
        if (y !== -16'sd28)
            $fatal(1, "Test 2 failed");

        $display("All tests passed");
        $finish;
    end

endmodule
```

接著執行你三年前應該做過的事情：

```
iverilog -g2012 -Wall -s tb_multiplier \
    -o sim.vvp multiplier.v tb_multiplier.v

vvp sim.vvp

gtkwave wave.vcd
```

`iverilog` 負責編譯，而 `vvp` 才是真正執行 Simulation 的工具。

[image](https://www.google.com/s2/favicons?domain=https://steveicarus.github.io\&sz=32)

steveicarus.github.io+1



預期的 Waveform 示意：輸入在 falling edge 更新，輸出在下一個 rising edge 更新。

如果你可以順利跑完這個範例，並理解每個 signal 為什麼在這個時間點變化，就可以開始寫 Convolution Core 了。

# **四、Verilog 語法需要複習哪些？**

你不需要重新看完整本 Verilog 教科書。以下是針對這次 Project 整理的重點。

| 語法或觀念                     | 用途                   | 重要程度  |
| ------------------------- | -------------------- | ----- |
| `module`、`input`、`output` | 模組化設計                | ★★★★★ |
| `wire`、`reg`              | Signal 宣告            | ★★★★★ |
| `assign`                  | Combinational Logic  | ★★★★★ |
| `always @(*)`             | Combinational Block  | ★★★★★ |
| `always @(posedge clk)`   | Sequential Logic     | ★★★★★ |
| Blocking `=`              | 組合邏輯                 | ★★★★★ |
| Non-blocking `<=`         | 時序邏輯                 | ★★★★★ |
| `signed`、`$signed()`      | 有號乘法                 | ★★★★★ |
| Bit Width、Sign Extension  | 避免 Overflow          | ★★★★★ |
| `parameter`、`localparam`  | 可調整的硬體架構             | ★★★★☆ |
| `generate`、`genvar`       | 產生多個 PE              | ★★★★☆ |
| Counter、FSM               | Folding、Scheduling   | ★★★★★ |
| Array                     | Pixel Buffer、Weights | ★★★★★ |
| `valid`、`ready`           | Pipeline、流量控制        | ★★★★★ |
| `$readmemh`               | 讀入 Python 生成的測資      | ★★★★☆ |
| `$display`、`$fatal`       | 自動驗證結果               | ★★★★☆ |

其中有幾個觀念我認為你尤其需要重新複習。

## **4.1 Hardware Programming 與 Software Programming 的差異**

例如以下兩段 Python 與 Verilog。

```
for i in range(9):    y += x[i] * w[i]
```

```
always @(*) begin
    y = 0;
    for (integer i = 0; i < 9; i = i + 1)
        y = y + x[i] * w[i];
end
```

Python 中的迴圈是依序執行九次。

但 Verilog 中，固定次數的 combinational `for` loop 通常會被 synthesis tool 展開成對應的硬體電路，並不是使用同一個 multiplier 跑九個 clock cycles。

**Combinational Loop**

通常推導出 9 個乘法運算硬體

**Sequential Folding**

1 個乘法器、跨 cycles 重複使用

這就是為何你們的 Folding Architecture 需要 Counter、MUX 和 Accumulator，而不是單純寫一個 `for` loop。

## **4.2 Blocking 與 Non-blocking**

你以前刻 CPU Pipeline 時應該有碰過。

```
always @(posedge clk) begin
    stage1 <= input_data;
    stage2 <= stage1;
    stage3 <= stage2;
end
```

**Pipeline Register 運作複習**

ResetNext clock&#x20;

假設每個 clock 輸入依序為 1、2、3……

這跟 CPU 的 IF、ID、EX、MEM、WB pipeline 概念一樣，只是我們這次的 Pipeline 會是 Multiplication、Partial Sum、Final Sum 等運算階段。

## **4.3 Signed Arithmetic 與 Bit Width**

這個部分可能是這次最容易踩雷的地方。

假設 input pixel 與 weight 都使用 signed INT8。

| Signal                     | 建議 Bit Width    |
| -------------------------- | --------------- |
| Input                      | 8 bits          |
| Weight                     | 8 bits          |
| Product                    | 16 bits         |
| 9 個 Product 的 Accumulation | 20 bits（安全保守配置） |
| 最終 Output                  | 32 bits（方便統一介面） |

\\[ W\_{\text{acc}}=W_x+W_w+\lceil\log_2 9\rceil=20 \\]

你們應該讓所有 Architecture 使用相同的 arithmetic specification，否則實驗的 Area 差異可能只是 Bit Width 不同，而不是架構本身造成的。

# **五、新工具 1：Yosys — Logic Synthesis**

**這是你這次最重要的新工具。**

你以前寫 Verilog 時，可能只需要確認電路的行為正確。但寫出正確的 RTL，不代表硬體架構是有效率的。

## **5.1 Synthesis 到底在做什麼？**

例如：

```
assign y = (a & b) | c;
```

Synthesis 會將它轉換成實際可以使用的邏輯元件。

概念示意：實際 synthesis 也可能將整個運算映射到單一複合邏輯閘。

更複雜的電路也是如此。Yosys 可以將 `*`、`+`、`if`、`case`、Register 等轉換為對應的硬體元件。

## **5.2 最基本的 Yosys 操作**

以剛剛的 multiplier 為例：

```
yosys
```

進入 Yosys Command Line 後：

```
read_verilog multiplier.v
hierarchy -top multiplier
proc
opt
stat
```

這時候你可以看到 RTL 層級的 Hardware Resource，例如：

```
$mul
$dff
$mux
```

接著執行：

```
synth -top multiplier
stat
```

就可以看到 synthesis 後的 generic logic cells，例如 AND、OR、XOR、MUX、DFF 等。

也可以直接在 terminal 執行：

```
yosys -p "read_verilog multiplier.v; \
    synth -top multiplier; stat"
```

## **5.3 Yosys 可以視覺化硬體架構**

```
yosys -p "read_verilog multiplier.v; \
    hierarchy -top multiplier; \
    proc; opt; \
    show -format svg -prefix multiplier"
```

這會嘗試透過 Graphviz 生成電路結構圖。對初學者而言非常有幫助，因為你可以直接確認：

- 自己寫的 RTL 有沒有產生預期的 multiplier 數量。
- Folding 是否真的只使用一個 multiplier。
- Pipeline Registers 是否真的存在。
- 是否意外產生 Latch。
- 是否出現不預期的大型 MUX。

不過，建議在 RTL 層級查看 schematic。完整 gate-level 的 Convolution Core 可能包含數千個元件，反而不容易閱讀。

## **5.4 Generic Gate Count 不等於實際 Area**

假設兩種架構的 synthesis 結果如下（虛構範例）：

| Cell  | Folded | Parallel |
| ----- | ------ | -------- |
| AND   | 200    | 1,800    |
| XOR   | 120    | 1,080    |
| MUX   | 80     | 30       |
| DFF   | 140    | 160      |
| Total | 540    | 3,070    |

不能直接宣稱 Parallel 的實際面積是 Folded 的 5.69 倍，因為不同邏輯閘的面積並不相同。

這就需要下一個東西：**Standard Cell Library**。

# **六、新工具 2：Standard Cell Library**

Standard Cell Library 並不是一套需要操作的軟體，而是一組描述實際硬體元件特性的資料。

這次你最需要認識的是 `.lib`（Liberty File）。

裡面包含：

| 資訊                    | 用途              |
| --------------------- | --------------- |
| Cell Function         | 邏輯閘的功能          |
| Cell Area             | 元件面積            |
| Propagation Delay     | 訊號傳遞延遲          |
| Setup / Hold Time     | Flip-flop 的時序要求 |
| Pin Capacitance       | 負載特性            |
| Power Characteristics | 功耗分析            |

例如，以下是簡化的概念示意，並非實際製程數據：

```
cell (AND2) {
    area : 2.0;
    ...
}

cell (XOR2) {
    area : 4.0;
    ...
}

cell (DFF) {
    area : 8.0;
    ...
}
```

有了這些資訊，你才能得到更有意義的面積估計：

\\[ A\_{\text{total}}=\sum_i N_i A_i \\]

## **建議使用 SkyWater SKY130**

如果老師或助教沒有提供指定的 Technology Library，我推薦使用開源的 SKY130 standard cell library。

- 製程：130 nm。
- Library：`sky130_fd_sc_hd`。
- 比較條件：Typical Corner、25°C、1.8V。
- 不需要真的製造晶片。

可以從 [OpenROAD 的 SKY130 Liberty File](https://github.com/The-OpenROAD-Project/OpenROAD/blob/master/test/sky130hd/sky130hd_tt.lib?utm_source=chatgpt.com) 取得範例 library。

[image](https://www.google.com/s2/favicons?domain=https://github.com\&sz=32)

GitHub+1



130 nm 雖然不是現在先進的製程，但對你們研究架構之間的相對差異已經足夠。

## **6.1 使用 Yosys 進行 Technology Mapping**

假設你已經將 library 存成 `cells.lib`。

建立 `synth.ys`：

```
read_verilog multiplier.v

synth -top multiplier -noabc

dfflibmap -liberty cells.lib

abc -liberty cells.lib

clean
check

stat -liberty cells.lib

write_verilog -noattr mapped.v
```

執行：

```
yosys -s synth.ys
```

這裡新增了幾個指令：

| 指令              | 意義                                                    |
| --------------- | ----------------------------------------------------- |
| `dfflibmap`     | 將 Flip-flop 映射到 Cell Library                          |
| `abc`           | Combinational Logic Optimization 與 Technology Mapping |
| `stat -liberty` | 根據 Cell Library 計算面積                                  |
| `write_verilog` | 輸出 Gate-level Netlist                                 |

ABC 通常由 Yosys 呼叫，你不需要另外學習如何直接操作它。

[image](https://www.google.com/s2/favicons?domain=https://github.com\&sz=32)

GitHub+1



做到這裡，你們就能開始比較不同 Convolution Architecture 的 **Standard Cell Area**。但這不包含實際布線、SRAM macro 或完整晶片的 Physical Area。

# **七、新工具 3：OpenSTA — Static Timing Analysis**

這應該是你以前完全沒有碰過，但在這次 Project 中非常重要的工具。

## **7.1 為什麼 Icarus 無法測量 Fmax？**

假設你在 Testbench 裡寫：

```
always #5 clk = ~clk;
```

代表你的 clock period 為 10 ns，也就是 100 MHz。

但即使你改成：

```
always #0.5 clk = ~clk;
```

你的 RTL Simulation 也可能照樣正確，彷彿電路可以運作在 1 GHz。

**這不是因為你的硬體真的可以跑到 1 GHz，而是 RTL Simulation 預設沒有實際邏輯閘的 propagation delay。**

OpenSTA 就是為了解決這個問題。

## **7.2 Static Timing Analysis 原理**

簡化示意：Clock-to-Q、組合邏輯延遲與 Setup Time 的總和。

時脈週期必須滿足：

\\[ T\_{\text{clk}}\geq T\_{\text{cq}}+T\_{\text{comb}}+T\_{\text{setup}} \\]

這裡先忽略 clock skew、uncertainty 等額外因素。

### **Timing Analysis 概念模擬**

Combinational Delay

**6.4 ns**

Clock Period

**10.0 ns**

Data Arrival + Setup TimeAvailable Clock Period

Estimated Fmax

# **142.9 MHz**

Timing Slack

# **3.00 ns**

Timing Met

固定 Clock-to-Q = 0.4 ns、Setup Time = 0.2 ns 的簡化模型。

Pipelining 的目的，就是將原本很長的 Combinational Delay 分割到不同 Clock Cycles。

## **7.3 OpenSTA 如何操作？**

OpenSTA 主要使用 Tcl 指令，你不需要完整學習 Tcl 語言，會寫簡單的 script 即可。

它至少需要三個東西：

- Gate-level Netlist：剛才 Yosys 產生的 `mapped.v`。
- Standard Cell Library：`cells.lib`。
- Timing Constraints：定義 clock period、input/output delay 等條件。

建立 `timing.tcl`：

```
read_liberty cells.lib

read_verilog mapped.v

link_design multiplier

create_clock -name clk \
    -period 10 [get_ports clk]

set_input_delay -clock clk 0 \
    [get_ports {a* b* rst}]

set_output_delay -clock clk 0 \
    [get_ports {y*}]

report_checks -path_delay max

report_worst_slack -max

exit
```

執行：

```
sta timing.tcl
```

OpenSTA 就會提供對應的 Timing Report。

[image](https://www.google.com/s2/favicons?domain=https://opensta.readthedocs.io\&sz=32)

OpenSTA+1



你主要需要看懂這幾個名詞：

| 名詞                 | 意義                           |
| ------------------ | ---------------------------- |
| Startpoint         | Timing Path 起點               |
| Endpoint           | Timing Path 終點               |
| Data Arrival Time  | 資料實際到達時間                     |
| Data Required Time | 資料最晚必須到達的時間                  |
| Slack              | Required Time − Arrival Time |
| Critical Path      | 最限制時序的路徑                     |
| Setup Violation    | 資料太晚到達                       |
| Hold Violation     | 資料太早變化                       |
| WNS                | Worst Negative Slack         |

對這次 Project 而言，Setup Timing、Critical Path 與 Fmax 是最重要的部分。

上述 Tcl 是入門用的簡化設定。正式比較各個 Convolution Architecture 時，需要統一 clock constraints、input transition、output load 與 I/O delay，並確認沒有未被分析的 timing paths。

沒有 Place & Route、沒有實際 wire parasitics 的情況下，得到的 Fmax 應稱為 **Post-synthesis Estimated Fmax**，不是晶片實測頻率。

# **八、Memory Bandwidth Analysis 需要額外的軟體嗎？**

**不需要。Icarus + Python 就足夠。**

回顧你們 Proposal 的三個 Memory Architecture：

| 項目                       | 所需工具                     |
| ------------------------ | ------------------------ |
| A. Bandwidth Constraints | Icarus + Testbench       |
| B. Sliding Window        | Verilog + Icarus + Yosys |
| C. Optional Line Buffer  | Verilog + Icarus + Yosys |

A 的部分可以在 Testbench 控制 input data 的供應速度，或是設計 bandwidth-limited memory model。

例如，原本每個 Cycle 可以輸入一組 Window，但現在每三個 Cycle 才能提供一組。

比較不同 Memory Bandwidth 下：

\\[ \text{Utilization}= \frac{\text{Actual Throughput}} {\text{Peak Compute Throughput}} \\]

這不需要你額外學習 SRAM Simulator、gem5 或 DRAMSim。

只需要先定義清楚 Bandwidth 的單位（例如 bits/cycle），並在 Testbench 中忠實模擬這個限制。Sliding Window 的部分則要記錄實際輸入的 pixel 數量與資料重用情形。

# **九、建議的開發環境與安裝方式**

考慮到你主要使用 Windows，也有 Linux 遠端工作站的使用經驗，我推薦 **Windows + WSL2 Ubuntu + VS Code**。

## **9.1 安裝基本工具**

在 Ubuntu terminal 中：

```
sudo apt update

sudo apt install -y \
    iverilog \
    gtkwave \
    yosys \
    graphviz \
    make \
    git \
    python3 \
    python3-pip \
    python3-venv
```

Python 環境：

```
python3 -m venv .venv

source .venv/bin/activate

pip install numpy matplotlib pillow
```

確認安裝：

```
iverilog -V
vvp -V
yosys -V
gtkwave --version
```

## **9.2 或者直接安裝 OSS CAD Suite**

如果不想分開設定很多 EDA Tool，我也推薦：

[OSS CAD Suite — GitHub Releases](https://github.com/YosysHQ/oss-cad-suite-build/releases?utm_source=chatgpt.com)

這是一套將多個開源硬體設計工具打包在一起的環境，包含 Yosys、Icarus Verilog、GTKWave、Verilator 等工具。官方也建議 Windows 使用者透過 WSL 使用 Linux 版本。

[image](https://www.google.com/s2/favicons?domain=https://github.com\&sz=32)

GitHub+1



OpenSTA 則可以另外安裝。

如果你使用 Ubuntu 22.04，可以嘗試：

```
sudo apt install opensta
```

但 Ubuntu 24.04 的官方套件庫目前沒有同樣的 `opensta` 套件，因此可能需要透過官方 repository 的 build 或 Docker 安裝方式。

[image](https://www.google.com/s2/favicons?domain=https://packages.ubuntu.com\&sz=32)

Package Search Results -- opensta+1



官方來源：[OpenSTA GitHub](https://github.com/parallaxsw/OpenSTA?utm_source=chatgpt.com)。

## **9.3 VS Code Extensions**

| Extension                                        | 用途                             |
| ------------------------------------------------ | ------------------------------ |
| WSL                                              | 在 Windows 操作 Linux 專案          |
| Verilog-HDL/SystemVerilog/Bluespec SystemVerilog | Syntax Highlighting            |
| Python                                           | Golden Model、實驗程式              |
| WaveTrace                                        | Optional，在 VS Code 查看 Waveform |
| GitLens                                          | Optional，組員協作                  |

不需要安裝太多 Extension，真正執行編譯、Simulation、Synthesis 的仍然是前面介紹的 command-line tools。

# **十、建議的 Project Directory Structure**

以你們現在的專題為例，我會建議這樣管理：

```
convolution-hw/
│
├── rtl/
│   ├── conv_baseline.v
│   ├── conv_folded.v
│   ├── conv_parallel.v
│   ├── conv_pipelined.v
│   ├── sliding_window.v
│   └── line_buffer.v       # Optional
│
├── tb/
│   ├── tb_conv.v
│   ├── tb_bandwidth.v
│   └── tb_sliding_window.v
│
├── python/
│   ├── golden_model.py
│   ├── generate_testcases.py
│   └── analyze_results.py
│
├── data/
│   ├── input.hex
│   ├── weights.hex
│   └── expected.hex
│
├── scripts/
│   ├── synth.ys
│   └── timing.tcl
│
├── lib/
│   └── cells.lib
│
├── build/
├── results/
├── Makefile
├── .gitignore
└── README.md
```

這樣四個組員即使分別開發不同 Architecture，也可以共用 Golden Model、Testbench、Synthesis Script 與 Timing Script。

尤其重要的是 RTL Interface 和 Bit Width 要提前統一。

# **十一、你們最後需要收集哪些實驗數據？**

這張表可以直接作為你們開發時的 checklist。

| Metric               | 使用工具               | 意義                     |
| -------------------- | ------------------ | ---------------------- |
| Functional Accuracy  | Python + Icarus    | 結果正確性                  |
| Multiplier Count     | Yosys              | Computational Resource |
| Register Count       | Yosys              | Pipeline、Buffer 成本     |
| Cell Count           | Yosys              | 硬體資源                   |
| Standard Cell Area   | Yosys + Liberty    | 面積估計                   |
| Critical Path Delay  | OpenSTA            | 時序瓶頸                   |
| Fmax                 | OpenSTA            | 最大時脈頻率估計               |
| Latency (cycles)     | Icarus             | 單一輸入的延遲                |
| Initiation Interval  | Icarus             | 接收新資料的間隔               |
| Throughput (pixel/s) | Python             | 實際運算效能估計               |
| Memory Access Count  | Testbench          | Data Reuse 效果          |
| Compute Utilization  | Testbench + Python | 運算資源利用率                |
| Throughput / Area    | Python             | 硬體效率                   |

其中最重要的是 Latency 與 Throughput 不要搞混。

\\[ \text{Throughput}=\frac{f\_{\text{clk}}}{II} \\]

上式假設每個 iteration 產生一個 output。

### **Architecture Performance Calculator**

Clock Frequency

**100 MHz**

Initiation Interval (II)

1 cycle3 cycles9 cycles

Latency

**4 cycles**

Steady-state Throughput

# **33.33**

Million pixels/sec

Single-output Latency

# **40.0 ns**

假設沒有 memory stall，且每個 iteration 產生一個 pixel。

例如 Pipeline 可能讓 Latency 從 1 cycle 增加到 4 cycles，但因為 Fmax 提升，而且仍然每 cycle 可以接受一組新資料，最終 Throughput 反而提高。

這正是你們要研究的內容。

# **十二、我建議你的複習順序**

考慮到現在已經是 12/15，而你們 Final Presentation 的截止日期是 12/25，我不建議花太多時間重新閱讀 Verilog 的完整教材。直接透過以下小練習恢復手感會比較有效。

### **複習與環境建置 Checklist**

0/21

**Phase 1 — 恢復 Verilog 手感（1–2 小時）**

重新安裝 iverilog、vvp、GTKWave

完成一個 signed multiplier 與 testbench

使用 GTKWave 確認 clock、reset 與輸出

複習 blocking / non-blocking assignment

**Phase 2 — 恢復 Sequential Logic（2–3 小時）**

實作 Counter 與 Accumulator

練習兩階段 Pipeline

加入 valid signal 並確認時序

複習 signed arithmetic、bit width

**Phase 3 — 學習 Yosys（1–2 小時）**

對簡單 multiplier 執行 synth、stat

查看 RTL schematic

取得 Standard Cell Library

完成 Technology Mapping 與 Area Report

**Phase 4 — 學習 OpenSTA（2–4 小時）**

安裝 OpenSTA

讀取 Liberty 與 Gate-level Netlist

設定 Clock Constraint

理解 Critical Path、Slack、Estimated Fmax

**Phase 5 — 正式 Project**

統一各架構的 I/O 規格

共用 Python Golden Model 與 Testbench

完成各個 Convolution Core

比較 Area、Latency、Throughput

完成 Bandwidth 與 Sliding Window 實驗

以上時間是粗略的學習工時估計，不含正式專題實作及可能遇到的環境安裝問題。指令範例也尚未在你的電腦環境實際執行驗證。

# **十三、哪些東西完全不用學？**

如果是 CVSD 的正式課程，可能還需要碰到很多其他工具，但你們這次不必學以下內容：

| 技術              | 不需要的原因                         |
| --------------- | ------------------------------ |
| Cadence Innovus | 不做 Place & Route               |
| Calibre         | 不做 DRC、LVS                     |
| SPICE           | 不做 Transistor-level Simulation |
| FPGA Deployment | 不需要實體硬體展示                      |
| AXI / AHB       | 不整合完整 SoC                      |
| UVM             | 對目前的驗證規模太複雜                    |
| SRAM Compiler   | 不做真實 SRAM Macro                |
| OpenLane        | 不需要完整 RTL-to-GDSII Flow        |
| CUDA / GPU      | 與這次 RTL 設計無關                   |
| HLS             | 你們研究的是自行設計 RTL Architecture    |

**總結來說，你現在只需要恢復以前的 Verilog + Icarus 能力，再學會 Yosys、OpenSTA，以及一點 Liberty 和 Tcl 的概念。**

以你原本的資工背景，我認為工具本身的學習難度不會特別高。真正需要適應的是從以前的「我的程式算得對不對」，轉換成這堂課的「我的程式最後會變成什麼硬體，以及這個硬體需要多少資源、能跑多快」。

另外，在正式開始之前，值得先向助教確認課程是否有提供 Synopsys Design Compiler、指定的 Cell Library 或實驗環境。如果有，可能直接使用課程提供的工具會比自行建置 Open-source Toolchain 更省時間。