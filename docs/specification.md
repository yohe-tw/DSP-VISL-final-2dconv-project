# 固定規格與 RTL 介面

本文件定義組員共用的行為。更換運算核心時，先用同一張影像、同一組權重和同一份 Golden Model 驗證。

## 一張圖怎麼算

| 項目 | 約定 |
| --- | --- |
| 影像 X | 32×32、單通道，signed INT8（−128 到 127） |
| 權重 K | 3×3、單輸出通道，signed INT8。每張圖開始前可更換，整張運算期間保持不變 |
| 空間規則 | stride 1、無 padding、dilation 1，從左到右，再從上到下 |
| 輸出 Y | 30×30，共 900 個 signed INT32。保留原始總和，無 bias、activation、量化或截斷 |
| 數學定義 | valid cross-correlation，kernel 不翻轉。專題沿用 2D convolution 的名稱 |
| 索引 | 影像、kernel、輸出皆為 row-major，座標從 0 算起 |

對每個 0 ≤ r,c < 30 的輸出位置，取 X 左上角為 (r,c) 的 3×3 區塊，與 K 同位置相乘後相加。

```text
Y[r,c] = sum(X[r+i,c+j] * K[i,j] for i,j in {0,1,2})
```

例如只把 K[0,2] 設成 1，其餘設成 0，第一個輸出應為 X[0,2]，最後一個應為 X[29,31]。這正是 `asymmetric` 測試。若改用數學上會翻轉 kernel 的 convolution，要連同這份規格、Python 與 RTL 一起調整。

### 位寬

每對 signed INT8 相乘後存成 signed 16-bit。單一乘積最小為 −128 × 127 = −16256，最大為 −128 × −128 = 16384，九項總和範圍為 **−146304 到 147456**。RTL 在加法前明確做符號延伸到 32 bits。NumPy 先轉成 int32 再相乘，避免在加總前就溢位。

### 一般灰階圖的介面轉換

[灰階模式](walkthrough.md)在 Python 端先將 0 到 255 的像素減 128，再餵給標準 INT8 介面。RTL 和 Golden Model 逐筆比對通過後，對 RTL 結果加回 `128 × sum(K)`，得到未截斷的灰階運算值。只有輸出成 PNG 時套用濾鏡的顯示規則。直接傳入 signed CSV 時不做上述轉換。可選的 `--convolution` 在送入核心前旋轉權重，核心的對位相乘規則始終相同。

## 核心介面

一筆輸入代表一個完整 window。輸出端預設永遠可收，沒有 out_ready。這使不同延遲與不同接收速率的單輸出核心能共用同一個 testbench。

| 訊號 | 方向與位寬 | 取樣規則 |
| --- | --- | --- |
| clk | in 1 | 上升緣取樣 |
| rst | in 1 | 同步高有效，清空有效狀態。reset 期間不計交易 |
| window | in 72 | 九個像素，每個 lane 各自視為 signed INT8 |
| weights | in 72 | 九個同位置權重。第一筆前設好，最後一筆輸出前不換 |
| in_valid | in 1 | 來源有一筆完整 window 要送 |
| in_ready | out 1 | 核心可以接收。baseline 在 rst=0 時恆為 1 |
| out_valid | out 1 | 每個為 1 的上升緣收一筆，連續為 1 表示連續輸出 |
| out_data | out signed 32 | 僅 out_valid=1 時比對，順序與被接收的 window 相同 |

兩條 72-bit bus 都使用 lane = 3×i + j，位段為 `[8*lane +: 8]`。例如第一個 window 的排列如下。

```text
lane 0  X[0,0]   bits  7:0     lane 1  X[0,1]   lane 2  X[0,2]
lane 3  X[1,0]   bits 31:24    lane 4  X[1,1]   lane 5  X[1,2]
lane 6  X[2,0]   bits 55:48    lane 7  X[2,1]   lane 8  X[2,2]  bits 71:64
```

- 上升緣同時看到 `in_valid && in_ready` 才算接收。若 valid=1 且 ready=0，來源保持 valid 和資料，直到完成交易。
- 一筆已接收的輸入只允許產生一筆輸出。空拍不算輸入，允許先前在途的結果繼續輸出。
- 送出第 900 個 window 後，來源拉低 valid，直到收齊 900 筆結果。測試之間會 reset，沒有跨圖重疊。
- 定義 latency 為輸出取樣邊緣編號減去對應輸入接收邊緣編號。testbench 在下降緣準備資料，在上升緣讀取暫存器更新前的訊號。

| 上升緣編號 | 當拍接收 | 當拍取走的結果 |
| --- | --- | --- |
| 0 | window A | 無 |
| 1 | window B | Y(A) |
| 2 | 空拍 | Y(B) |
| 3 | window C | 無 |
| 4 | 空拍 | Y(C) |

## Baseline 的資料路徑

[conv3x3_parallel.v](../rtl/core/conv3x3_parallel.v) 用 9 個乘法器同時計算 p0 至 p8。8 個二輸入加法構成 balanced adder tree，最深路徑有 4 層加法。下圖的 s 編號表示該部分和涵蓋哪些乘積。

```text
第一層    s01 = p0+p1       s34 = p3+p4      s56 = p5+p6     s78 = p7+p8
第二層    s012 = s01+p2                      s5678 = s56+s78
第三層    s01234 = s012+s34
第四層    result = s01234+s5678
輸出      out_data 與 out_valid 一起暫存
```

這四層是組合邏輯深度。樹內沒有 pipeline register，只有輸出暫存器，因此 latency 為 1 cycle，連續供料的 initiation interval（II）為 1。合成後工具可重排運算、合併等值位元，RTL 的四層不等於最終只有四個 standard cell。

## U2 雙路和系統介面

U2 每次交易包含同一輸出列相鄰的兩個 window，起始欄為 0、2、…、28。window[71:0] 放左窗，window[143:72] 放右窗。共用一組 72-bit weights，out_data[31:0] 回傳左點、[63:32] 回傳右點，兩者皆為 signed INT32，共用 valid。450 筆交易共輸出 900 點。外部輸出端假設能每拍接收兩點。

接上 [conv_front](../rtl/memory/README.md) 時，以 src_valid、src_ready 和 read_count 決定每拍實際讀取量，頻寬模式整張圖固定。系統開始計時時包含組成第一個窗口的時間。

## 比較條件

正式基準共用 [SKY130 HD TT](../config/sky130/README.md) 與 [timing.sdc](../config/timing.sdc)。分別量測單獨 core 與包含供料器的 system。外部儲存、記憶體位址來源和載入權重的成本未計入。具體計時和面積定義見[評估方法](evaluation.md)。
