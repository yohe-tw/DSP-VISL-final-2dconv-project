# SKY130 HD Liberty

固定使用 [sky130_fd_sc_hd__tt_025C_1v80.lib](sky130_fd_sc_hd__tt_025C_1v80.lib)，供 Yosys 的 dfflibmap、ABC、stat 和 OpenSTA 共用。檔案已隨 repo 提供。

| 項目 | 值 |
| --- | --- |
| 元件庫 | SkyWater SKY130，High Density Standard Cells |
| PVT | Typical / Typical，25°C，1.8 V |
| 單位 | 時間 1 ns，電容 1 pF。5 fF 負載在 SDC 中寫成 0.005 |
| 來源 | [OpenSTA test/sky130hd 的原始檔案](https://github.com/The-OpenROAD-Project/OpenSTA/blob/f2b40e9b06403c02b8b22eaf7a9de2a540cd990c/test/sky130hd/sky130_fd_sc_hd__tt_025C_1v80.lib) |
| OpenSTA commit | `f2b40e9b06403c02b8b22eaf7a9de2a540cd990c` |
| SHA-256 | `92eb4e93a3d4c2563018ac81cdec2f02fdeaced9b39337ed5c141fa63e0ad8f8` |
| 上游元件庫 | [SkyWater 提供的 sky130_fd_sc_hd](https://github.com/google/skywater-pdk-libs-sky130_fd_sc_hd) |
| 授權 | [上游 Apache License 2.0](https://github.com/google/skywater-pdk-libs-sky130_fd_sc_hd/blob/main/LICENSE)，[隨附副本](LICENSE) |

Liberty 檔從上述 OpenSTA 原始碼封存檔逐位元複製。`.gitattributes` 關閉此檔的換行轉換，`python scripts/run.py all` 會在合成前核對 SHA-256。更換製程、版本或 corner 後，需為所有架構重新映射與計時。

此資料夾提供邏輯合成和時序分析所需的 cell 資料。佈局、繞線與 SRAM macro 都在本次實驗範圍之外。
