# 多 Agent 协作时序图（实验三）

> 在 GitHub / VS Code Markdown 预览中可直接渲染为图形；源文件为 `sequence-diagram.mmd`。

## 1. 主流程时序图

```mermaid
sequenceDiagram
    autonumber
    participant U as 用户
    participant B as 消息总线与编排器
    participant M as Manager
    participant P as Planner
    participant D as DataAgent
    participant W as Writer
    participant C as Checker

    U->>B: USER_TASK 下达汇报任务
    B->>M: 投递 M-001（任务信封）
    M-->>B: 任务拆解与分派计划
    B->>P: TASK_ASSIGN M-002
    P-->>B: 大纲初稿 + 数据需求清单
    B->>D: DATA_REQUEST M-003（含 CSV 路径）
    D-->>B: DATA_RESULT 状态/完成度统计
    B->>P: DATA_RESULT M-004（数据回传）
    P-->>B: 结合数据的定稿大纲
    B->>W: OUTLINE_HANDOFF M-005（大纲+数据）
    W-->>B: 汇报初稿 DRAFT
    B->>C: DRAFT_HANDOFF M-006（初稿+大纲+数据）
    C-->>B: REVIEW_RESULT 审核结论

    alt 审核结论为“需修改”（最多 1 轮）
        B->>W: REVIEW_RESULT M-007（修改意见+原稿）
        W-->>B: 修订稿
        B->>C: DRAFT_HANDOFF M-008（修订稿复审）
        C-->>B: REVIEW_RESULT 复审结论
    end

    B->>M: REVIEW_RESULT 终审结论 + 最终成稿
    M-->>U: FINAL_REPORT 汇总交付
```

## 2. 消息类型与交接关系

```mermaid
flowchart LR
    U([用户]) -->|USER_TASK| M[Manager]
    M -->|TASK_ASSIGN| P[Planner]
    P -->|DATA_REQUEST| D[DataAgent]
    D -->|DATA_RESULT| P
    P -->|OUTLINE_HANDOFF| W[Writer]
    W -->|DRAFT_HANDOFF| C[Checker]
    C -->|REVIEW_RESULT 驳回| W
    C -->|REVIEW_RESULT 通过| M
    M -->|FINAL_REPORT| U
```

## 3. 编排器内部处理时序（单条消息）

```mermaid
sequenceDiagram
    participant WF as Workflow
    participant BUS as MessageBus
    participant CLI as openclaw agent CLI
    participant A as 目标 Agent

    WF->>BUS: send() 写 messages.jsonl + inbox/
    BUS-->>WF: Message(msg_id)
    WF->>BUS: receive() 记录 MESSAGE_RECEIVED
    WF->>CLI: --message-file prompts/xxx.txt --json
    CLI->>A: 会话消息（独立 session-key）
    A-->>CLI: Markdown 回复
    CLI-->>WF: JSON {payloads[0].text, meta}
    WF->>BUS: complete() 写 outbox/ + AGENT_REPLY 事件
    WF->>BUS: 进入下一交接，send() 下一条消息
```
