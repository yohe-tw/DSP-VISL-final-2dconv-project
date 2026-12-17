# 共用測資

[model/golden.py](../../model/golden.py) 每次重建以下輸入與答案，無須提交生成檔。預設輸出到 `build/conv3x3_parallel/<case>/`。

| case | 輸入或權重 | 要檢查的行為 |
| --- | --- | --- |
| random | NumPy default_rng(42) 依序產生完整 INT8 範圍的 image、kernel | 連續 900 個 window |
| asymmetric | 同一張影像，僅右上角權重為 1 | 第 (r,c) 個答案等於 image[r,c+2]，抓翻轉或轉置 |
| zero | 全零影像配亂數權重 | 每一點都為 0 |
| max | 兩者全 −128 | 每一點都為 147456 |
| min | 影像全 −128，權重全 127 | 每一點都為 −146304 |
| gaps | random 的資料，每 5 個送入週期插入 1 個空拍 | 數值與順序保持一致，空拍不產生額外輸出 |

CSV 是有號十進位矩陣，無標題。HEX 是逐行一個元素的二補數，從左到右、由上到下排列。image 與 kernel 各用 2 個十六進位數字，expected 與 actual 各用 8 個。輸入影像為 32×32，kernel 為 3×3，結果為 30×30。
