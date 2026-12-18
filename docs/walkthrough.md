# 從灰階照片追到 Verilog 的一個輸出

先給大家看結果，再追一個像素。只要講清楚 **誰準備資料、誰算答案、誰判斷對錯**，就能把這個 baseline 接到後續的 folding、pipeline 和 memory 實驗。

## 先跑示範

從 repo 根目錄執行。環境需求見 [README](../README.md)。

```powershell
python scripts/run.py sim --image examples/camera32.png --filter edge --wave --output build/demo.png
Start-Process .\build\conv3x3_parallel\photo_edge\inspect.html
```

右圖的 900 個灰階值來自 Verilog 模擬。先停在預設的 **Y[7,10]**，等大家算出 211，再按一次右方向鍵，觀察輸入的 3×3 框往右移一格。相鄰兩個視窗有六個共同像素，這就是後面要研究的資料重用。

### 先認識各個角色

| 檔案 | 在這次示範的工作 | 打開先找 |
| --- | --- | --- |
| [scripts/run.py](../scripts/run.py) | 選核心、準備測資、啟動模擬、收回輸出 | main、simulate |
| [model/grayscale.py](../model/grayscale.py) | 讀圖片、處理 signed INT8 的偏移、寫回圖片 | load_pixels、save_result |
| [model/golden.py](../model/golden.py) | 用 NumPy 計算獨立參考答案，寫出給模擬器的檔案 | golden、write_case |
| [rtl/core/conv3x3_parallel.v](../rtl/core/conv3x3_parallel.v) | 每次接一個完整 window，計算九項內積 | lanes、sum01 到 result、always |
| [tb/tb_conv3x3.sv](../tb/tb_conv3x3.sv) | 產生 clock、reset 和輸入，逐點比對、計時、寫出數值 | sent、received、prev_fire、out_valid |
| [model/inspect.html.in](../model/inspect.html.in) | 讀取這次模擬資料，在瀏覽器重建被選取的九個乘積 | show |

```text
圖片 → 灰階減 128 → signed image ─┬─ NumPy 算整張圖 → expected.hex ────────────┐
實際送入的 kernel ────────────────┤                                             │
                                  └─ image.hex + kernel.hex → testbench         │
                                                                 │               │
                                                    一個 window 和九個權重       │
                                                                 ↓               ↓
                                                           RTL core ──→ 逐點核對
                                                           out_data       │
                                                                          ↓
                                     output.png ← 灰階還原 ← actual.csv ← actual.hex
```

兩條路徑共用輸入與規格，各自取 window 和做乘加。把 expected.hex 接到 testbench 比對端，RTL 只看得到 clk、rst、window、weights 和 in_valid。即使移除 Golden Model 的比對線路，RTL 的計算依然只取決於這些輸入。

## 1．一張圖如何變成數字

讀 [grayscale.py](../model/grayscale.py) 的 `load_pixels()`。一般 8-bit 灰階的範圍是 0 到 255，而硬體把每組 8 個位元解讀為 −128 到 127。例如直接把 200 的位元交給 signed INT8，硬體會讀成 −56。這裡先在較寬的型別做 200 − 128 = 72，維持像素亮暗的順序。

輸入 32×32，視窗 3×3、stride 1、無 padding。左上角可用的 row 和 col 都是 0 到 29，因此有 30 × 30 = 900 筆輸出。第 221 筆的 **零起算索引是 220**，座標是 (220 ÷ 30 的整數商, 220 % 30) = (7,10)。

```text
原圖 X[7:10, 10:13]        減 128 送進 RTL          邊緣偵測 K
 15    18    19           -113   -110   -109           0    -1     0
 17    96    51           -111    -32    -77          -1     4    -1
 64    87    93            -64    -41    -35           0    -1     0
```

**輸出 Y[7,10] 對應原圖中心 X[8,11]。** 它的數值等於中心的四倍減掉上、下、左、右四點。用原始像素手算為 4 × 96 − 18 − 87 − 17 − 51 = **211**。

## 2．先看 Golden Model 如何驗算

在 [golden.py](../model/golden.py) 找 `golden()` 第 18 到 23 行。

```python
windows = sliding_window_view(image, (3, 3))
return np.sum(windows * kernel, axis=(-2, -1), dtype=np.int32)
```

1. `checked_int8` 先檢查形狀、整數型別與範圍。像素和權重在相乘前都轉成 int32，避免乘法已經溢位才放大結果。
2. `windows.shape` 是 `(30, 30, 3, 3)`。前兩維選擇輸出位置，後兩維選擇視窗內的一格。例如 `windows[7,10]` 就是上面的九個 signed 數字。
3. NumPy 把同一份 3×3 kernel 套在每個位置。乘法是對位相乘，`axis=(-2,-1)` 表示只加總最後兩維。留下前兩維，結果是 30×30。
4. `write_case()` 把矩陣由左到右、由上到下攤平。image.hex 有 1024 行，kernel.hex 有 9 行，expected.hex 有 900 行。每行一個二補數十六進位數，例如 −32 寫成 `e0`，−1 寫成 `ff`，211 寫成 `000000d3`。

這一步不包含硬體時脈，所以 Python 執行所花的時間和 RTL 能跑的頻率分別量測。

## 3．再看 RTL 如何算一個 window

### 九組乘法同時存在

在 [conv3x3_parallel.v](../rtl/core/conv3x3_parallel.v) 第 17 到 26 行，`generate for` 在電路展開時產生九份硬體。這個 for 不會讓一顆乘法器連跑九拍。每一份稱為一個 lane。

```verilog
wire signed [7:0] pixel  = window[8*i +: 8];
wire signed [7:0] weight = weights[8*i +: 8];
wire signed [15:0] product = pixel * weight;
assign term[i] = {{16{product[15]}}, product};
```

- 一條 72-bit bus 裝了 9 × 8 bits。`[8*i +: 8]` 表示從 bit 8i 起往高位取 8 bits。lane 0 取 [7:0]，lane 4 取 [39:32]，lane 8 取 [71:64]。
- 以中心 lane 4 為例，`pixel = -32`、`weight = 4`，乘積為 −128。16-bit 的 `ff80` 擴成 32-bit 的 `ffffff80`。複製符號位可保留負值。
- 這九個乘積後面還要相加，先延伸到 32 bits 才能保留累加範圍。

### Balanced Adder Tree

第 29 到 36 行將九個乘積用八次加法組成一棵樹。用這筆資料沿著實際 wire 名稱走一次。

```text
term[0..8]     0    110      0    111   -128     77      0     41      0
第 1 層        sum01 = 110     sum34 = -17    sum56 = 77    sum78 = 41
第 2 層        sum012 = 110 + 0 = 110         sum5678 = 77 + 41 = 118
第 3 層        sum01234 = 110 + (-17) = 93
第 4 層        result = 93 + 118 = 211
```

同一層的運算可以同時進行。最長相依鏈經過四次加法，這些都是組合邏輯。從乘法到最後加總的中途沒有暫存器，因此四層加法不等於四拍。對照 [S2 和 S4](../rtl/common/conv_pipelined.v)，可以看到它們分別在哪些層間插入暫存器，以及如何延遲 valid 對齊結果。

### 輸出暫存器

第 38 到 46 行在上升緣以 `<=` 同時更新 out_data 和 out_valid。rst 是同步高有效。baseline 的 in_ready 在 rst=0 時一直為 1，能每拍接受一筆。只有 out_valid=1 的值會被收走，空拍時不應根據 out_data 的內容判斷有沒有資料。

## 4．Testbench 怎麼送整張圖、驗證 RTL

在 [tb_conv3x3.sv](../tb/tb_conv3x3.sv) 第 16 到 18 行，dut 是接受測試的核心。時脈每 10 ns 反相一次，週期 20 ns。第 39 到 49 行用 `$readmemh` 載入三個 HEX 檔，將 kernel 打包到 weights，然後結束 reset。

### 地址怎麼算

第 52 到 62 行在下降緣準備下一個 window。下面將 P9 的 `LANES=1`、`lane=0` 代入，省略外圈迴圈。這裡的 LANES 指同時處理幾個輸出點，與 P9 內部的九組乘法器分開計數。

```systemverilog
r = sent / OW;
c = sent % OW;
for (i=0; i<9; i=i+1)
    window[8*i +: 8] = image[(r+i/3)*W + c+i%3];
```

W=32 是輸入每列寬度，OW=30 是輸出每列寬度。sent=220 時 r=7、c=10。lane 4 對應的列位移為 4/3 的整數商 1，欄位移為 4%3 的餘數 1，輸入位址就是 (7+1) × 32 + (10+1) = **267**。image[267] 是原圖的 96，轉為 signed 後是 −32。

### 何時算真的送出去

- 第 63 到 78 行在上升緣檢查握手。只有 `in_valid && in_ready` 時 sent 才前進。valid 有效而 ready 為低時，held 會鎖住這筆資料供下一拍重試。P1、P3 可用這個介面表達忙碌。
- 第 79 到 91 行只在 out_valid 為 1 時比較 `out_data` 的每個 32-bit 結果與 `expected[received]`。任何 X、Z 或不相等都會失敗並列出座標。比對成功才寫入 actual.hex。
- sent 和 received 分開計數。P9 的 out_valid 對齊前一拍是否成功接收。各架構都依自己的 latency 和 II 檢查輸出時刻與接收間隔。收完 900 筆後另看 16 拍，檢查多餘輸出。

### 對照 GTKWave

```powershell
gtkwave build/conv3x3_parallel/photo_edge/wave.vcd
```

先加入 clk、in_valid、in_ready、out_valid、sent、received、out_data，再展開 dut 加入 result、sum01234、sum5678 和 lanes[4] 的 pixel、weight、product。負數訊號請以 signed decimal 顯示。

| 本範例時間 | 此時觀察到的資料 |
| --- | --- |
| 4440 ns，下降緣 | testbench 準備 Y[7,10] 的視窗，組合邏輯算出 result=211 |
| 4450 ns，上升緣，cycle 220 | 核心接收這個 window，暫存器在該時間點的 nonblocking update 後呈現 211。testbench 這次取樣讀到前一筆 |
| 4460 ns，下降緣 | 下一個 window 已經進入組合邏輯，out_data 仍是 211 |
| 4470 ns，上升緣，cycle 221 | testbench 取樣到 211 並記錄第 221 筆輸出，同一上升緣後輸出暫存器更新成下一筆 |

這就是 **latency 1 cycle、穩態 1 output/cycle**。波形上 4450 ns 已能看到 211，因為波形顯示該時刻所有更新完成後的值。testbench 在上升緣先讀前一拍的值，再由 nonblocking assignment 更新暫存器。

## 5．把 RTL 結果變回圖片

讀 [run.py](../scripts/run.py) 的 `simulate()`。Icarus 用 iverilog 編譯，再由 vvp 執行。腳本讀回 actual.hex，將 32-bit 位元解讀為 signed INT32，reshape 為 30×30。整張圖再次與 expected 比對，再交給 [save_result()](../model/grayscale.py) 輸出。

| 檔案 | 這一層的數值 |
| --- | --- |
| expected.csv | Python 對 signed 輸入算出的 INT32 標準答案 |
| actual.csv | RTL 對 signed 輸入算出的 INT32 原值 |
| grayscale.csv | 把偏移補回後，原本 0 到 255 灰階像素的加權和，保留正負數 |
| output.png | 使用濾鏡顯示規則及 0 到 255 的範圍限制 |
| inspect.html | 用同一份輸入和運算結果重建各點的乘積，可離線點選 |
| wave.vcd | 加上 --wave 才產生，供 GTKWave 查看暫存器和握手變化 |

偏移還原來自分配律。每個像素減 128 後，加權和少掉了 128 × 所有權重的總和，因此 `灰階加權和 = RTL 結果 + 128 × sum(K)`。edge 權重總和是 0，這一點的 RTL 與灰階原值都是 211。identity 權重總和是 1，同一點則由 RTL 的 −32 還原為 96。blur 權重總和是 16，先加回 2048，再於顯示時除以 16。

最後才處理顯示。edge 取絕對值顯示兩個方向的邊緣，blur 做整數四捨五入，sharpen、identity 和自訂 kernel 直接保留數值，所有 PNG 都限制在 0 到 255。若要測誤差，請讀取截斷前的 CSV。

## 6．會議收尾可以做的兩個實驗

1. 換 `--filter identity`。可以預測輸出是原圖去掉四周一圈。再拿剛才的第 221 點確認灰階值是 96。
2. 用 [top_right.csv](../examples/top_right.csv) 跑一次預設模式，再加 `--convolution` 跑第二次。前者選原圖右上角 X[7,12]=19，後者把權重旋轉 180°，選到左下角 X[9,10]=64。這也能說明為什麼要用不對稱 kernel 測方向。

再用同一張圖對照雙路運算與水平重用。下面這組在 72 bits/cycle 下需要 481 拍。將 `--bits` 改成 24，時間延長到 961 拍。兩次的 actual.csv 和 output.png 皆與前面 P9 的結果逐位元組相同。可在 [系統 testbench](../tb/tb_system.sv) 追蹤供料與等待的週期，再對照[整套實驗結果](ablation.md)。

```powershell
python scripts/run.py sim --core conv3x3_unfold2 --memory M1 --bits 72 --image examples/camera32.png --filter edge --wave
Get-Content build/sys_unfold2_m1/72/sim_summary.csv
```

範例圖片取自 [scikit-image 0.21 的 camera](https://scikit-image.org/docs/0.21.x/api/skimage.data.html#skimage.data.camera)，攝影者 Lav Varshney，CC0。原圖每個 16×16 區塊取平均並四捨五入成整數，形成 [camera32.png](../examples/camera32.png)。組員可直接使用這份 32×32 檔案。
