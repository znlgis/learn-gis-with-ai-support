# SLD 样式（1-11）

- `parks.sld`：公园面，填充 `#f59e0b`（0.75）、描边 `#92400e`（1.5），Title `Parks Orange`；
- `roads_major.sld`：主要道路线，trunk 红 `#dc2626`、primary 橙 `#ea580c`、secondary 琥珀 `#f59e0b`、其余（含 link）灰 `#64748b`；
- 两个文件均由 `run.py` 用 `xml.etree.ElementTree` 解析校验（检查命名空间、CssParameter 的 name、颜色值），校验结果写入 `outputs/sld_validation.json`；
- 另有一份刻意缺命名空间的失败样例 `invalid_missing_namespace.sld`，用于课堂演示“SLD 校验失败”，不要上传到 GeoServer。

上传（预演环境，**未在本机实跑**）：见 `../ops/README.md` 的 REST 示例。
