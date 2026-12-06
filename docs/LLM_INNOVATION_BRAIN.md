# 创新功能 LLM 决策桥（Windows）

更新：2026-12-06

## 目标

创新功能（`innovation_memory_task`）在本地规则未命中或需要自然对话时，调用 Windows 上的小模型生成结构化决策；动作仍由车端校验并执行。

## 模型与运行时

- 模型：`Qwen3-0.6B-Q4_K_M.gguf`（约 397MB）
- 运行时：`llama.cpp` `llama-server` b13004
- GPU：`--device Vulkan0 -ngl 99`（RTX 4060 Laptop）
- 上下文：`-c 4096 --parallel 1`
- 关闭 thinking：`--reasoning off`
- 模型文件：`runtime/brain/models/`（`runtime/` 已在 `.gitignore` 中忽略，不提交模型）
- 启动脚本：`runtime/brain/start-hidden.vbs`（隐藏窗口，手动启动，不设开机自启）

## 连接方式

车端无法直接访问 Windows 的 Wi-Fi 地址，因此使用反向 SSH 隧道：

```text
Windows: ssh -N -R 18080:127.0.0.1:8080 smartpension
车端:    http://127.0.0.1:18080/v1/chat/completions
```

## 车端调用流程

```text
/voice_recognition/raw (accepted=False)
  -> innovation_memory_task.on_raw
  -> handle_free_text
  -> 本地 MemoryStore 查物品/路线
  -> llm_decide(context)
  -> Windows llama-server
  -> JSON decision
  -> 车端校验 intent / point
  -> set_goal / store.remember / device_queue / say
```

## 请求上下文

每轮请求必须包含：

- `mode=innovation`
- `robot.state`、`current_point`、`patrol_paused`
- `waypoints`：A客厅、B书房、C厨房、D卧室、HOME起点
- `memory`：物品 -> 点位
- `sensors`：仅放真实读取到的值；读不到时为空
- `pending`：待澄清/待确认状态
- 用户原话

## 系统提示词字段

```json
{
  "intent": "find_object/remember_object/navigate/light_on/light_off/chat/idle/stop/unknown",
  "item": "物品或空",
  "point": "A/B/C/D/HOME 或空",
  "reply": "不超过40个中文字符",
  "confidence": 0.0
}
```

约束：

- 只使用 context 中的事实，不编造传感器数据；
- 不声称已经执行动作；
- 找物 `intent=find_object`，`item=物品`；
- 去某地 `intent=navigate`，`point=点位`；
- 信息不足 `intent=unknown`，只问一个简短问题。

## 车端执行规则

- `find_object`：`MemoryStore.lookup`；有记忆则 `set_goal`，无记忆则请用户补充；
- `remember_object`：`MemoryStore.remember`；
- `navigate`：校验点位后 `set_goal`；
- `light_on/light_off`：走现有 `device_queue` / `HomeGateway`；
- `stop`：本地立即 `deactivate`；
- `chat`：仅 `self.say(reply)`，不执行动作；
- `confidence < 0.45`：按未听懂处理；
- LLM 超时/断网/非法 JSON：回退现有脚本，不执行动作。

## 传感器保护

若用户询问温度、湿度、光照、烟雾、灯状态：

1. 车端 `collect_sensors` 读取真实值；
2. 全部读取失败时不调用 LLM，直接说“我现在读不到这个数据”；
3. 有真实值时把值放进 `sensors`，提示词只允许使用这些值。

## 验收结果

- Qwen3-0.6B Q4 GPU：20/20 次请求成功，未崩溃；
- 压缩后 prompt 约 237 tokens；GPU 缓存后首 token 约 20ms；
- 找钥匙用例输出 `intent=find_object`、`point=D`；
- 旧 Qwen2.5-0.5B 模型已删除，旧 Windows 目录已清理。
