# Evaluation 評估方法

先把[規格](specification.md)固定，再用同一批測資與同一組合成條件比較。每次執行產生的報告放在 `build/<core>/`。這份文件以 [P9 基準快照](../results/summary.csv) 說明各數字的來源。

## 1．功能與時序行為

| 要回答的問題 | 工具 | 怎麼看 |
| --- | --- | --- |
| 數值正確嗎 | Python / NumPy | Golden Model 以 INT32 算完整影像，輸出 expected.csv |
| 順序、筆數與每拍行為正確嗎 | Icarus Verilog、vvp | testbench 按 out_valid 逐筆檢查。每張應有 900 筆，第一個錯誤印出 row、col、expected、actual、cycle |
| 哪一拍開始出錯 | GTKWave，選用 | 以 `--wave` 產生 VCD，看 clk、rst、in_valid、in_ready、out_valid、out_data |
| 面積與使用的 cell | Yosys、ABC | RTL 資源看 rtl.rpt，SKY130 映射後看 area.rpt |
| 關鍵路徑與可行週期 | OpenSTA | 在 timing.rpt 看 setup、hold、Startpoint、Endpoint、slack 和時序約束覆蓋情況 |

六組[標準測資](../tb/vectors/README.md)涵蓋亂數、方向、零、兩端極值與空拍。每組比對 900 個 INT32，拒絕 X/Z、過早輸出與逾時。收完後再觀察 16 拍，檢查多餘輸出。P9 額外檢查每拍可接收且 out_valid 恰好落後一拍。其他單輸出版本共用順序比對，需再依各自設計檢查宣稱的 latency 和 II。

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

穩態速率可另算 `(outputs − 1) / (output_span − 1)`，前提是有多筆分開取樣的結果。比較 memory 時，系統計時起點改成第一筆外部讀取可發生的時刻，包括準備第一個 window、換列與最後排空。請在結果表註明 core 或 system。

## 3．三種 throughput

以下全部換算成「每拍可完成幾個輸出像素」，方便找瓶頸。假設權重已載入、輸出可隨時接收。

| 名稱 | 計算或取得方式 |
| --- | --- |
| Compute throughput | Ideal 持續供料下量測。若每拍有 M 個乘法且每點要 9 次，乘法資源給出的理想上限為 M/9，還需考慮輸出路數與控制開銷 |
| Memory throughput | 理想穩態上限為輸入頻寬 B（bits/cycle）除以每輸出的新讀取量 R（bits/output）。另記實際讀取總量 |
| Effective throughput | 整張圖有效輸出數 ÷ 系統實測總週期。穩態理想上限取 compute 和 memory 兩者較小值 |
| 每秒輸出量 | outputs/cycle × 實際採用的 clock frequency。MHz 乘上 outputs/cycle 可直接得到 Moutputs/s |
| 面積效率 | 每秒輸出量 ÷ 同範圍的 standard cell area。core 與含 buffer 系統分開列 |

例如 P9 在 24 bits/cycle、重讀 9 個像素時，供料上限為 24/72 = 1/3 output/cycle。換成水平重用後，同一列可達 24/24 = 1。這是[待驗證的上限](ablation.md)，目前的 testbench 直接送完整 window。若硬體提高 Fmax，固定 bits/cycle 將同步提高所需 bits/s。比較固定外部頻寬時也要換算這一項。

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
