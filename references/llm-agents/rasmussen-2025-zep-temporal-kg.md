---
type:
  - "[[Reference]]"
  - "[[Paper]]"
id: rasmussen-2025-zep-temporal-kg
title: "Zep: A Temporal Knowledge Graph Architecture for Agent Memory"
url: https://arxiv.org/abs/2501.13956
tier: secondary
verified: true
checked: 2026-12-02
authors:
  - "Rasmussen"
  - "Paliychuk"
  - "Beauvais"
  - "Ryan"
  - "Chalef"
year: 2025
tags:
  - reference
  - llm-agents
  - agent-memory
subject:
  - "[[agent-memory]]"
  - "[[kg-construction]]"
uses:
  - "[[graphiti-tool]]"
  - "[[large-language-model]]"
cites:
  - "[[anokhin-2025-arigraph]]"
  - "[[graphiti]]"
---

에이전트 메모리용 시간 인지 지식 그래프 엔진(Graphiti) 설계 프리프린트. 사건 시간·기록 시간 이중 시간축(§2.1) — 새 엣지가 모순 엣지를 무효화할 때 삭제 대신 기존 엣지의 `t_invalid` 를 새 엣지의 `t_valid` 로 설정(§2.2.3). DMR 94.8% (MemGPT 93.4%, §4.2).

[원문](https://arxiv.org/abs/2501.13956)

사용 근거(원문): "its core component Graphiti -- a temporally-aware knowledge graph engine"
