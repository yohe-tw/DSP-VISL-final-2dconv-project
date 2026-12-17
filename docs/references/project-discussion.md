那我會再上修 **2D Convolution Hardware Architecture** 的可行性。如果你有實作過 CPU pipeline、forwarding、hazard detection，而不只是理解其理論，那你的 Verilog 能力其實已經超過我前面假設的程度。

我認為你們可以選擇這個題目：

**Design and Analysis of 2D Convolution Hardware Architectures: Trade-offs among Computational Parallelism, Pipelining, and Memory Bandwidth**

不過，我建議保留完整的研究題目，將實作拆成不同完成階段，而不是一開始就承諾完成完整的硬體加速器。

# **一、CPU Pipeline 經驗能轉移多少？**

| CPU 實作經驗               | Convolution 對應技術             | 能力轉移程度 |
| ---------------------- | ---------------------------- | ------ |
| ALU                    | MAC、Adder Tree               | 非常高    |
| Pipeline Register      | Convolution Pipeline         | 非常高    |
| Data Forwarding        | PE 之間的資料傳遞                   | 中      |
| Hazard Detection       | Data Dependency、Stall        | 高      |
| Pipeline Control       | Valid Signal、Buffer Control  | 高      |
| Register File          | Pixel Buffer                 | 中高     |
| Load / Store           | Memory Interface             | 中高     |
| Instruction Scheduling | Folding、Operation Scheduling | 中      |

而且 Convolution 有一個相較 CPU 非常大的優勢：**Data Flow 是固定且可預測的。**

你不需要處理 instruction decoding、branch hazard、不同指令的資料相依性，也不需要設計複雜的 forwarding unit。

基本上，一個 fully pipelined convolution 的 control logic 會比五階段 pipeline CPU 簡單許多。

你真正需要額外學習的主要是：

- Signed arithmetic 與 bit width。
- Folding 下的運算排程。
- Line Buffer 與影像資料重用。
- Logic Synthesis 與 Timing Analysis。

# **二、我建議你們實作的完整架構**

綠色部分是主要實作目標，黃色部分是進階實作目標。三種 Computing Core 為可替換的架構，而非同時運作。

建議統一以下實驗規格：

| Specification    | 建議設定                 |
| ---------------- | -------------------- |
| Image Size       | 32×32 或 64×64        |
| Kernel Size      | 3×3                  |
| Input Channel    | 1                    |
| Output Channel   | 1                    |
| Input Precision  | INT8                 |
| Weight Precision | INT8                 |
| Accumulator      | INT32                |
| Stride           | 1                    |
| Padding          | 無（Valid Convolution） |
| Weight           | 可設定，運算期間固定           |
| HDL              | Verilog              |
| Golden Model     | Python / NumPy       |

先不要碰 Multi-channel CNN、浮點運算、AXI Interface 或真正的 SRAM Macro。這些都不是研究問題的必要條件。

# **三、將題目拆成三個獨立的研究變因**

## **1. Computational Parallelism**

研究增加運算資源可以帶來多少效能提升。

Fully Folded

# **1**

Multipliers

## **9**

Cycles / pixel

Partially Folded

# **3**

Multipliers

## **3**

Cycles / pixel

Fully Parallel

# **9**

Multipliers

## **1**

Cycles / pixel

課程對應：Folding、Scheduling、Resource Allocation、Parallel Processing。

實作難度：★★☆☆☆

這部分是最基本的研究，應該一定要完成。上面的 cycles 是不考慮額外控制及 I/O overhead 的理想值。

## **2. Pipelining**

研究相同運算資源下，如何提高 Clock Frequency。

**Non-pipelined Architecture**

**Pipelined Architecture**

簡化 datapath 示意，省略實際加法樹的其他分支。

可以比較不同 Pipeline Depth：

| Metric            | No Pipeline | 2-stage | 4-stage |
| ----------------- | ----------- | ------- | ------- |
| Multipliers       | 相同          | 相同      | 相同      |
| Adders            | 相同          | 相同      | 相同      |
| Registers         | 少           | 中       | 多       |
| Critical Path     | 預期較長        | 預期較短    | 預期最短    |
| Latency in Cycles | 低           | 中       | 高       |
| Fmax              | 待測          | 待測      | 待測      |

課程對應：Pipelining、Critical Path Analysis。

實作難度：★★☆☆☆

**這部分以你的 CPU pipeline 經驗，應該不會是太大的問題。**

## **3. Memory Bandwidth**

這部分是我認為最有研究價值，但也最容易讓 Scope 失控的地方。

好消息是，你們其實不需要真的實作 SRAM，就能研究 Memory Bandwidth。

先考慮相鄰的兩次 Convolution：

已取得資料

新取得資料

你們可以做三種程度的 Memory Architecture。

| 版本 | 實作方式                                      | 難度    |
| -- | ----------------------------------------- | ----- |
| A  | Testbench 模擬每 cycle 可傳入多少資料               | ★☆☆☆☆ |
| B  | Register-based Sliding Window，重用六個 pixels | ★★☆☆☆ |
| C  | 完整 Line Buffer，逐 pixel 輸入整張影像             | ★★★☆☆ |
| D  | 真實 SRAM Macro、Memory Banking              | ★★★★★ |

**我建議必做 A、B，C 視時間完成，D 完全不做。**

如此一來，即使沒有 SRAM，也能得到 Memory Bandwidth 對整體效能的實驗結果。

# **四、這個題目能產生什麼有意義的結果？**

我會將你們的核心研究假說設定成：

> Increasing computational parallelism does not necessarily improve system throughput when memory bandwidth is limited.

也就是增加運算資源不一定能提升整體效能，因為可能遭遇 Memory Bottleneck。

假設每個 pixel 是 8 bits，weights 已經儲存在硬體內部，且不考慮 row boundary、初始化及 output bandwidth。

### **Convolution Throughput 理論模擬**

Multiplier 數量

13918

Input Memory Bandwidth

**24 bits/cycle**

Memory Architecture

無 Data Reuse（72 bits/output）

Sliding Window（24 bits/output）

Line Buffer（理想穩態 8 bits/output）

Compute Throughput

**1.00**

Memory Throughput

**1.00**

Effective Throughput

**1.00**

Effective Throughput

# **1.00**

pixels / cycle

Compute Utilization

# **100%**

目前瓶頸：Compute 與 Memory 平衡

理論上限模型，並非 RTL 實測結果。18 個 multiplier 假設有兩組完整運算核心及足夠的資料供應能力；未考慮 pipeline overhead、邊界及 buffering stalls。

這種實驗會讓你們的專題不只是展示課堂上學過的技術，而是進一步探討不同技術之間的關係。

例如，你們可能發現增加 Multiplier 從 9 到 18 幾乎沒有提升 Throughput，但改用 Sliding Window 之後，同樣的硬體資源就能得到更好的利用率。

這就是一個有意義的 Architecture Design 結果。

# **五、更新後的可行性評估**

| 工作項目                   | 難度    | 建議       |
| ---------------------- | ----- | -------- |
| Python Golden Model    | 1/5   | 必做       |
| Baseline Convolution   | 1/5   | 必做       |
| Balanced Adder Tree    | 1/5   | 必做       |
| Pipelined Convolution  | 2/5   | 必做       |
| Folded Convolution     | 2/5   | 必做       |
| Bandwidth Simulation   | 2/5   | 必做       |
| Sliding Window         | 2.5/5 | 建議完成     |
| 2-parallel Unfolding   | 2.5/5 | 建議完成     |
| Logic Synthesis        | 3/5   | 建議完成     |
| Static Timing Analysis | 3/5   | 建議完成     |
| Full Line Buffer       | 3.5/5 | Optional |
| SRAM Macro             | 4.5/5 | 不做       |

在你有 CPU pipeline 經驗的前提下，我現在認為這個題目的整體適配度如下：

課程契合度

**10/10**

演算法理解

**10/10**

現有 Verilog 能力適配度

**9/10**

架構分析空間

**10/10**

組員分工容易程度

**9.5/10**

期限內完成核心目標的可行性

**9/10**

Synthesis / Timing 工具掌握度

**6/10**

主觀評估，假設你曾經實作及除錯 CPU pipeline，其餘組員有基礎 Verilog 能力；並非實際完成機率。

# **六、建議四人分工**

| 組員   | 主要負責項目                                    |
| ---- | ----------------------------------------- |
| A    | Golden Model、Testbench、Baseline           |
| B    | Folding、不同 Computational Parallelism      |
| C（你） | Pipelining、Unfolding、模組整合                 |
| D    | Memory Bandwidth、Sliding Window、Synthesis |

Synthesis 與 Timing Analysis 建議全組第一週就一起跑通一次，不要全部留給 D 最後處理。

# **七、最終結論**

我現在會把這個題目重新排到 FIR Filter 前面，作為你們的第一選擇。

主要原因是它同時具有：

- 你們能夠負擔的 RTL 實作複雜度。
- 足夠多的課程設計技術。
- 清楚且可量化的研究問題。
- 與去年同學不同的研究重心。
- 足夠的工作內容供四人分工。
- 可以視進度自由擴張或縮減的 Scope。

**原本的英文題目完全可以保留，不需要修改。**

Proposal 裡只需要注意，不要寫成要完成完整的 SRAM-based accelerator，而是承諾實作多種 Convolution Core，並在不同 Memory Bandwidth Constraints 下進行效能分析。

我認為你們現在最大的未知數已經不是 Verilog 能力，而是能否順利完成 Logic Synthesis 與 Timing Analysis。只要能及早解決工具環境的問題，這個題目對你們而言是合理、有挑戰性但不至於過難的 Final Project。