# 影像資料供應

目前由 [testbench](../../tb/tb_conv3x3.sv) 從 32×32 影像組成完整的 3×3 window，直接送給 core。這代表理想供料。

後續在這裡加入 sliding window 與選做的 line buffer，對 core 維持同一組 window、in_valid、in_ready。先用同一份測資檢查 900 個 window 的順序和內容，再計算實際讀取量與停頓。詳見[實驗規劃](../../docs/ablation.md)。
