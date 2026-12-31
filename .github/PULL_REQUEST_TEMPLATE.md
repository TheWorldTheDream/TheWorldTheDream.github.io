## 贡献说明 (Summary)
- 涉及区块 / 地标 ID：
- 关联认领 Issue：#
- 制作方式：[ ] 人工开发  [ ] AI Agent 协作（注明 Agent 与使用的 Skill）

## 验收检查清单 (Acceptance Checklist — 详见 `docs/ACCEPTANCE_CRITERIA.md`)
- [ ] 已运行 `node pipeline/sync_catalog.mjs` 同步目录
- [ ] 已运行 `node pipeline/validate_region.mjs` 且 **0 Error**
- [ ] 数据源与模型均为开源可商用许可（ODbL / CC BY 4.0 / CC0 / MIT），无 `CC BY-NC` 或涉密/盗抓数据
- [ ] 坐标为标准 WGS84 锚点 + 右手 Y-up ENU 米制，建筑物无悬空、水路无 Z-fighting
- [ ] LoD3 地标已正确填写 `replacesOsmIds` / `cutoutRadiusM`，无与背景白模重叠重影
- [ ] 已在本地浏览器打开 `viewer.html` 验证 Low/Mid/High 切换流畅且控制台 0 报错

## 3D 渲染实拍截图 (Screenshots)
<!-- 请附上本地浏览器查看 `viewer.html?region=...` 的截图（建议包含全景与地标近景） -->
