---
type:
  - "[[Reference]]"
  - "[[Paper]]"
id: chhikara-2025-mem0
title: "Mem0: Building Production-Ready AI Agents with Scalable Long-Term Memory"
url: https://arxiv.org/abs/2504.19413
tier: secondary
verified: true
checked: 2026-12-02
authors:
  - "Chhikara"
  - "Khant"
  - "Aryan"
  - "Singh"
  - "Yadav"
year: 2025
tags:
  - reference
  - llm-agents
  - agent-memory
subject:
  - "[[agent-memory]]"
uses:
  - "[[large-language-model]]"
cites:
  - "[[rasmussen-2025-zep-temporal-kg]]"
  - "[[xu-2025-a-mem]]"
---

대화에서 사실을 추출·통합하는 장기 메모리 아키텍처 프리프린트. 후보 사실마다 LLM 이 ADD·UPDATE·DELETE·NOOP 중 하나를 선택해 중복·모순 처리(§2.1) — 그래프 변형(Mem0g)은 충돌 관계를 물리 삭제 대신 무효 표시(§2.2). LOCOMO 에서 OpenAI 대비 LLM-as-a-Judge 26% 상대 향상, 전체 컨텍스트 대비 p95 지연 91% 감소(초록).

[원문](https://arxiv.org/abs/2504.19413)
