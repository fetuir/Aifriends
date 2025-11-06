# AI Kids Companion

儿童心理陪伴机器人（文本模拟阶段）。

## 运行

1. 创建虚拟环境并安装依赖：

```bash
pip install -r requirements.txt
```

2. 在项目根目录创建 `.env` 文件，写入：

```bash
OPENAI_API_KEY=your_key_here
```

3. 启动：

```bash
python main.py
```

提示：启动后输入用户ID，然后在待机状态键入唤醒词“小星星”进入对话模式。在对话模式中输入“再见”返回待机。

## 项目结构

```
.
├─ main.py                 # 程序入口，文本模拟+唤醒词+对话循环
├─ dialogue_manager.py     # 多轮上下文、规则回复、LLM扩展点
├─ data_logger.py          # 按天归档的对话日志
├─ config.json             # 基础配置（唤醒词、语言、数据目录等）
├─ requirements.txt        # 依赖（含后续语音能力所需库）
├─ .gitignore
└─ data/                   # 运行时生成（logs/、users/）
```

## 接口对接预留点

- LLM：在 `dialogue_manager.py` 中的 `call_llm(messages)`；可在 `generate_ai_reply` 中切换到 LLM。
- TTS/STT：建议在 `main.py` 的输入输出层接入，保留了清晰的边界（当前为 `input()/print()`）。
- 安全与内容过滤：可在 `generate_ai_reply` 前后加过滤器。

## 数据持久化

- 用户上下文：`data/users/{user_id}.json`
- 对话日志：`data/logs/conversation_YYYYMMDD.json`


