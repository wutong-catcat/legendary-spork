# legendary-spork
一键查中国各个城市的“周边高分特色美食”和“当前城市 4A/5A 景区”。
# China City Guide MCP (`china-city-guide-mcp`)

专为机器人与智能硬件打造的一站式中国本土文旅导览 MCP Server。仅需挂载这 **1 个服务**，即可让大模型同时获得：
1. **`search_scenic_spots`**：一键筛选当前或指定城市的 **4A / 5A 级优质景区**（自动过滤普通公园与低分点位）。
2. **`search_local_food`**：一键检索当前或指定城市的 **高分地方特色美食**（自动过滤全国标准化连锁快餐，支持人均预算过滤）。

## 快速接入（支持 `uvx` 直接从 GitHub 拉起）

推送到 GitHub 后，任何支持 MCP 的客户端或机器人框架均可通过 `uvx` 免手动安装直接运行：

```json
{
  "mcpServers": {
    "china-city-guide": {
      "command": "uvx",
      "args": [
        "--from",
        "git+[https://github.com/wutong-catcat/china-city-guide-mcp.git](https://github.com/你的账号或组织名/china-city-guide-mcp.git)",
        "china-city-guide-mcp"
      ],
      "env": {
        "AMAP_API_KEY": "e539dddfe32e9c72cc4d4ba1a4e76688",
        "ROBOT_FIXED_CITY": ""
      }
    }
  }
}
